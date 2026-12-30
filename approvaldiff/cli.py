"""Argument handling and process exits for demos and verified replay scans."""

import argparse
import json
from pathlib import Path
import sys
from uuid import uuid4

from .demo import build_demo, print_demo
from .fixtures import (DEFAULT_SHIPPING_DIRECTORY, load_carrier, load_catalog,
                       load_plan_input, load_snapshot)
from .models import Adapter
from .planner import (DEFAULT_MAX_COMPARISONS, DEFAULT_MAX_LABELS, DEFAULT_MAX_ORDERS,
                      DEFAULT_MAX_TRANSITIONS, SearchLimit, UnsafeEndpoints, search)
from .release import assess, validate_order
from .replay import ReplayRun, scan
from .report import (build_plan_report, build_report, error_report, plan_error_report, write_report)


DEFAULT_REPORT_DIRECTORY = Path(__file__).resolve().parent.parent / "reports"


def _search_options(args) -> dict:
    return {"max_orders": args.max_orders, "max_transitions": args.max_transitions,
            "max_labels": args.max_labels, "max_comparisons": args.max_comparisons}


def _add_search_options(parser) -> None:
    parser.add_argument("--solver", choices=("exact", "exhaustive"), default="exact")
    parser.add_argument("--max-orders", type=int, default=DEFAULT_MAX_ORDERS,
                        help="Order budget for exhaustive search or --all-orders audit")
    parser.add_argument("--max-transitions", type=int, default=DEFAULT_MAX_TRANSITIONS,
                        help="Maximum label extensions in exact search")
    parser.add_argument("--max-labels", type=int, default=DEFAULT_MAX_LABELS,
                        help="Maximum total retained labels in exact search")
    parser.add_argument("--max-comparisons", type=int, default=DEFAULT_MAX_COMPARISONS,
                        help="Maximum subset comparisons in exact search")


def _protected_output(output: Path, *, input_directory: Path | None = None,
                      input_path: Path | None = None) -> bool:
    destination = output.resolve()
    if destination.is_relative_to(DEFAULT_SHIPPING_DIRECTORY.parent.resolve()):
        return True
    if input_directory is not None and destination.is_relative_to(input_directory.resolve()):
        return True
    return input_path is not None and destination == input_path.resolve()


def _order(value: str) -> tuple[str, ...]:
    result = tuple(component.strip() for component in value.split(","))
    if not all(result):
        raise argparse.ArgumentTypeError("Order must be a comma-separated list without empty components")
    return result


def _load_run(args) -> ReplayRun:
    catalogs = tuple(load_catalog(args.fixtures / f"catalog_{version}.json") for version in ("old", "new"))
    carriers = tuple(load_carrier(args.fixtures / f"carrier_{version}.json")
                     for version in ("old", "new")) if args.with_carrier else ()
    return ReplayRun(load_snapshot(args.fixtures / "approvals.json"), Adapter(args.candidate),
                     catalogs, args.run_id, carriers, args.max_replays)


def _print_scan(report: dict, gated: bool, output: Path | None) -> None:
    coverage = report["coverage"]
    print(f"ApprovalDiff scan {report['run_id']} (candidate: {report['candidate']})")
    print(f"Coverage: {coverage['received']}/{coverage['expected']} results; "
          f"complete: {coverage['complete']}")
    if report["summary"] is not None:
        summary = report["summary"]
        print(f"Changed calls: {summary['changed_tool_calls']}/{summary['requests']}; "
              f"final mismatches: {summary['final_mismatches']}; final holds: {summary['final_holds']}")
    route_labels = (("Selected order", "chosen_route"),
                    ("Minimum-hold recommendation", "recommended_route"))
    for label, key in route_labels:
        route = report[key]
        if route is not None:
            print(f"{label}: {','.join(route['order'])} ({route['direction']}); "
                  f"held IDs: {', '.join(route['held_ids']) or 'none'}")
    print(f"Offline preflight: {report['gate']['decision'].upper()} - {report['gate']['reason']}")
    if output is not None:
        print(f"Report: {output}")
    if not gated and report["gate"]["decision"] != "error":
        print("Inspection only: use --gate to return the preflight decision as the exit code.")


def _scan_command(args) -> int:
    output_allowed = True
    try:
        if args.output is not None and _protected_output(args.output, input_directory=args.fixtures):
            output_allowed = False
            raise ValueError("Report output must be outside the shipping input directory "
                             "and repository fixtures/")
        run = _load_run(args)
        if args.order is not None:
            validate_order(args.order, run.components)
        verified = scan(run)
        assessment = assess(verified, args.order, direction=args.direction, solver=args.solver,
                            **_search_options(args))
        report = build_report(run, verified, assessment, requested_order=args.order, direction=args.direction)
    except (OSError, ValueError) as failure:
        report = error_report(run_id=args.run_id, candidate=args.candidate, reason=str(failure),
                              requested_order=args.order, direction=args.direction)
    written_output = None
    if args.output is not None and output_allowed:
        try:
            write_report(args.output, report)
            written_output = args.output
        except (OSError, ValueError) as failure:
            report = error_report(run_id=args.run_id, candidate=args.candidate,
                                  reason=f"Report could not be written: {failure}",
                                  requested_order=args.order, direction=args.direction)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_scan(report, args.gate, written_output)
    exit_code = report["gate"]["exit_code"]
    return exit_code if args.gate or exit_code == 2 else 0


def _print_plan(report: dict, output: Path | None, gated: bool) -> None:
    print(f"ApprovalDiff rollout planner {report['run_id']}")
    optimization = report.get("optimization")
    if optimization is not None:
        print(f"Solver: {optimization['method']}; minimum holds: {optimization['minimum_hold_count']}")
        if optimization["orders_evaluated"]:
            print(f"Scored {optimization['orders_evaluated']}/{optimization['total_orders']} orders")
        stats = optimization.get("search_stats")
        if stats is not None:
            print(f"Exact search: {stats['states_processed']} states, "
                  f"{stats['extensions']} label extensions, "
                  f"{stats['subset_comparisons']} subset comparisons; "
                  f"max labels per state: {stats['max_labels_per_state']}")
        for route in report["all_order_scores"]:
            print(f"  {','.join(route['order'])}: {route['hold_count']} holds "
                  f"({', '.join(route['held_ids']) or 'none'})")
        for label, key in (("Selected order", "chosen_route"), ("Recommendation", "recommended_route")):
            route = report[key]
            print(f"{label}: {','.join(route['order'])}; held IDs: {', '.join(route['held_ids']) or 'none'}")
        greedy = optimization["greedy_route"]
        print(f"Greedy baseline: {','.join(greedy['order'])}; {greedy['hold_count']} holds; "
              f"saved: {optimization['holds_saved_vs_greedy']}")
    print(f"Automatic release: {report['gate']['decision'].upper()} - {report['gate']['reason']}")
    if output is not None:
        print(f"Report: {output}")
    if not gated and report["gate"]["decision"] != "error":
        print("Inspection only: use --gate to return the blocked release decision as the exit code.")


def _plan_command(args) -> int:
    output_allowed = True
    try:
        if _protected_output(args.output, input_path=args.input):
            output_allowed = False
            raise ValueError("Report output must be outside fixtures/ and must not overwrite its input")
        table_id, table = load_plan_input(args.input)
        if args.order is not None:
            validate_order(args.order, table.components)
        solution = search(table, method=args.solver, direction=args.direction, retain_scores=args.all_orders,
                          **_search_options(args))
        report = build_plan_report(table_id, table, solution, run_id=args.run_id, requested_order=args.order)
    except SearchLimit as failure:
        report = plan_error_report(run_id=args.run_id, reason=str(failure), requested_order=args.order,
                                   direction=args.direction, search_stats=failure.stats)
    except UnsafeEndpoints as failure:
        report = plan_error_report(run_id=args.run_id, reason=str(failure), requested_order=args.order,
                                   direction=args.direction, endpoint_findings=failure.endpoints)
    except (OSError, ValueError) as failure:
        report = plan_error_report(run_id=args.run_id, reason=str(failure),
                                   requested_order=args.order, direction=args.direction)
    written_output = None
    if output_allowed:
        try:
            write_report(args.output, report)
            written_output = args.output
        except (OSError, ValueError) as failure:
            report = plan_error_report(run_id=args.run_id, reason=f"Report could not be written: {failure}",
                                       requested_order=args.order, direction=args.direction)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_plan(report, written_output, args.gate)
    exit_code = report["gate"]["exit_code"]
    return exit_code if args.gate or exit_code == 2 else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline approval safety experiments")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Reproduce the Phase 1 shipping matrix")
    demo.add_argument("--candidate", choices=("broken", "fixed"), default="broken")
    demo.add_argument("--fixtures", type=Path, default=DEFAULT_SHIPPING_DIRECTORY)
    demo.add_argument("--json", action="store_true")
    replay = commands.add_parser("scan", help="Run and verify every replay for one candidate")
    replay.add_argument("--candidate", choices=("broken", "fixed"), required=True)
    replay.add_argument("--fixtures", type=Path, default=DEFAULT_SHIPPING_DIRECTORY)
    replay.add_argument("--with-carrier", action="store_true",
                        help="Include the independent carrier component C")
    replay.add_argument("--order", type=_order, help="Each component exactly once, for example A,B or B,A,C")
    replay.add_argument("--direction", choices=("forward", "rollback"), default="forward")
    replay.add_argument("--max-replays", type=int, default=10_000)
    _add_search_options(replay)
    replay.add_argument("--run-id", default=str(uuid4()))
    replay.add_argument("--output", type=Path, help="Report path; defaults to a unique file under reports/")
    replay.add_argument("--json", action="store_true", help="Print the full JSON report")
    replay.add_argument("--gate", action="store_true", help="Return 0=pass, 1=block, 2=error")
    plan = commands.add_parser("plan", help="Find the exact minimum for a complete unsafe-ID table")
    plan.add_argument("--input", type=Path, required=True)
    plan.add_argument("--order", type=_order,
                      help="Evaluate this order while retaining the optimum separately")
    plan.add_argument("--direction", choices=("forward", "rollback"), default="forward")
    _add_search_options(plan)
    plan.add_argument("--all-orders", action="store_true", help="Retain and display every scored order")
    plan.add_argument("--run-id", default=str(uuid4()))
    plan.add_argument("--output", type=Path, help="Report path; defaults to a unique file under reports/")
    plan.add_argument("--json", action="store_true")
    plan.add_argument("--gate", action="store_true", help="Block standalone tables; return 1=block, 2=error")
    args = parser.parse_args(argv)
    if args.command in ("scan", "plan"):
        if args.output is None:
            args.output = DEFAULT_REPORT_DIRECTORY / f"{args.command}-{uuid4()}.json"
        return _scan_command(args) if args.command == "scan" else _plan_command(args)
    try:
        report = build_demo(args.fixtures, Adapter(args.candidate))
    except (OSError, ValueError) as failure:
        print(f"approvaldiff: {failure}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_demo(report)
    return 0
