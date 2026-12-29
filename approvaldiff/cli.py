"""Argument handling and process exits for demos and verified replay scans."""

import argparse
import json
from pathlib import Path
import sys
from uuid import uuid4

from .demo import build_demo, print_demo
from .fixtures import DEFAULT_SHIPPING_DIRECTORY, load_carrier, load_catalog, load_snapshot
from .models import Adapter
from .release import assess, validate_order
from .replay import ReplayRun, scan
from .report import build_report, error_report, write_report


DEFAULT_REPORT_DIRECTORY = Path(__file__).resolve().parent.parent / "reports"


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
    print(f"Coverage: {coverage['received']}/{coverage['expected']} results; complete: {coverage['complete']}")
    if report["summary"] is not None:
        summary = report["summary"]
        print(f"Changed calls: {summary['changed_tool_calls']}/{summary['requests']}; "
              f"final mismatches: {summary['final_mismatches']}; final holds: {summary['final_holds']}")
    route_labels = (("Selected order", "chosen_route"), ("Zero-hold recommendation", "recommended_route"))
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
        if args.output is not None and args.output.resolve().is_relative_to(args.fixtures.resolve()):
            output_allowed = False
            raise ValueError("Report output must be outside the shipping input directory")
        run = _load_run(args)
        if args.order is not None:
            validate_order(args.order, run.components)
        verified = scan(run)
        assessment = assess(verified, args.order, direction=args.direction)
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
    replay.add_argument("--run-id", default=str(uuid4()))
    replay.add_argument("--output", type=Path, help="Report path; defaults to a unique file under reports/")
    replay.add_argument("--json", action="store_true", help="Print the full JSON report")
    replay.add_argument("--gate", action="store_true", help="Return 0=pass, 1=block, 2=error")
    args = parser.parse_args(argv)
    if args.command == "scan":
        if args.output is None:
            args.output = DEFAULT_REPORT_DIRECTORY / f"scan-{uuid4()}.json"
        return _scan_command(args)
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
