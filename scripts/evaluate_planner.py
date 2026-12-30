"""Reproduce Phase 4 correctness comparisons and one local measurement per case."""

import argparse
from collections import Counter
from dataclasses import asdict
import os
from pathlib import Path
import platform
import sys
from time import perf_counter
import tracemalloc


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from approvaldiff.planner import (DEFAULT_MAX_COMPARISONS, DEFAULT_MAX_LABELS, DEFAULT_MAX_ORDERS,
                                  DEFAULT_MAX_TRANSITIONS, MAX_STATES, SearchLimit, UnsafeState,
                                  UnsafeTable, solve, solve_exact)
from approvaldiff.report import write_report
from tests.oracle import reference_score, reference_solve
from tests.planning_cases import DEFAULT_SEED, seeded_cases


class EvaluationFailure(AssertionError):
    def __init__(self, case_id, table, reason):
        super().__init__(reason)
        self.case_id, self.table = case_id, table


def _measure(operation):
    """Measure search only, with one fresh tracemalloc session per invocation."""
    tracemalloc.start()
    started = perf_counter()
    result, error = None, None
    try:
        result = operation()
    except Exception as failure:
        error = failure
    finally:
        elapsed = perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    return result, error, {"elapsed_seconds": elapsed, "peak_python_bytes": peak}


def _mapping(table):
    return {frozenset(state.active): frozenset(state.unsafe_ids) for state in table.states}


def _verify_route(table, route):
    if len(route.order) != len(table.components) or set(route.order) != set(table.components):
        raise AssertionError("Search returned an invalid component permutation")
    expected_ids = reference_score(table.components, _mapping(table), route.order, route.direction)
    if route.held_ids != expected_ids or route.hold_count != len(expected_ids):
        raise AssertionError("Returned held IDs disagree with independent direct route scoring")


def _solution_data(solution):
    return {"method": solution.method, "complete": True, "optimal": True,
            "order": solution.best.order, "held_ids": solution.best.held_ids,
            "hold_count": solution.best.hold_count, "orders_evaluated": solution.orders_evaluated,
            "total_orders": solution.total_orders,
            "search_stats": asdict(solution.stats) if solution.stats is not None else None}


def _measure_case(case_id, table):
    oracle_order, oracle_ids = reference_solve(table.components, _mapping(table))
    samples = {}
    solutions = {}
    for method, solver in (("exact", solve_exact), ("exhaustive", solve)):
        result, error, measured = _measure(lambda: solver(table))
        if error is not None:
            raise AssertionError(f"{method} search failed for {case_id}: {error}") from error
        _verify_route(table, result.best)
        if result.best.hold_count != len(oracle_ids):
            raise AssertionError(f"{method} search disagrees with independent oracle for {case_id}")
        solutions[method] = result
        samples[method] = {**measured, **_solution_data(result)}
    repeat = solve_exact(table)
    _verify_route(table, repeat.best)
    if repeat.best != solutions["exact"].best:
        raise AssertionError(f"Exact search changed its representative on rerun for {case_id}")
    pattern = case_id.split("-")[1]
    return {"case_id": case_id, "pattern": pattern, "direction": "forward",
            "components": len(table.components), "requests": len(table.request_ids),
            "input": asdict(table), "oracle": {"order": oracle_order, "held_ids": oracle_ids,
                                                   "minimum_hold_count": len(oracle_ids)},
            "deterministic_rerun": True, "samples": samples}


def _clean_table(component_count):
    components = tuple(f"C{index:02d}" for index in range(component_count))
    states = tuple(UnsafeState(tuple(component for bit, component in enumerate(components)
                                     if mask & (1 << bit)), ())
                   for mask in range(1 << component_count))
    return UnsafeTable(components, ("clean-request",), states)


def _boundary_cases():
    results = []
    for component_count in (7, 9, 12):
        table = _clean_table(component_count)
        result, error, measured = _measure(lambda: solve_exact(table))
        if error is not None:
            raise EvaluationFailure(f"clean-k{component_count}", table,
                                    f"Exact search failed on clean k={component_count}: {error}") from error
        _verify_route(table, result.best)
        if result.best.hold_count != 0:
            raise EvaluationFailure(f"clean-k{component_count}", table,
                                    "A clean table did not produce zero holds")
        results.append({"case_id": f"clean-k{component_count}", "pattern": "all_clean",
                        "components": component_count, "states": len(table.states),
                        **measured, **_solution_data(result)})
    exhaustive_limited_table = _clean_table(9)
    exact_limited_table = _clean_table(3)
    for case_id, table, operation, expected_exception in (
        ("exhaustive-k9-budget", exhaustive_limited_table, lambda: solve(exhaustive_limited_table), ValueError),
        ("exact-transition-budget", exact_limited_table,
         lambda: solve_exact(exact_limited_table, max_transitions=1), SearchLimit),
    ):
        result, error, measured = _measure(operation)
        if result is not None or not isinstance(error, expected_exception):
            raise EvaluationFailure(case_id, table,
                                    f"{case_id} failed to stop with the expected limit exception")
        results.append({"case_id": case_id, **measured, "complete": False, "optimal": False,
                        "returned_order": None, "reason": str(error),
                        "search_stats": asdict(error.stats) if isinstance(error, SearchLimit) else None})
    return results


def _environment():
    return {"python": platform.python_version(), "implementation": platform.python_implementation(),
            "executable": sys.executable, "platform": platform.platform(),
            "machine": platform.machine(), "processor": platform.processor(),
            "logical_cpu_count": os.cpu_count()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "phase4-evaluation.json")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args(argv)
    if args.output.resolve().is_relative_to((ROOT / "fixtures").resolve()):
        parser.error("Measurement output must be outside the repository fixtures/ directory")
    report = {"schema_version": 1, "kind": "phase4_planner_evaluation",
              "seed": args.seed, "environment": _environment(), "complete": False,
              "configured_limits": {"max_transitions": DEFAULT_MAX_TRANSITIONS,
                                    "max_labels": DEFAULT_MAX_LABELS,
                                    "max_comparisons": DEFAULT_MAX_COMPARISONS,
                                    "exhaustive_max_orders": DEFAULT_MAX_ORDERS,
                                    "max_states": MAX_STATES},
              "measurement": {"clock": "time.perf_counter", "memory": "tracemalloc peak traced bytes",
                              "trials_per_case_method": 1, "warmups": 0,
                              "scope": "Search only; prebuilt validated table; tracemalloc enabled",
                              "limits": "Python allocations only, not process RSS; one local run per input",
                              "directions": ["forward"],
                              "oracle_and_deterministic_rerun": "Outside measured intervals"},
              "cases": [], "boundaries": []}
    current_id, current_table = None, None
    try:
        for current_id, current_table in seeded_cases(args.seed):
            report["cases"].append(_measure_case(current_id, current_table))
        counts = Counter(case["components"] for case in report["cases"])
        if counts != {count: 40 for count in range(2, 7)}:
            raise AssertionError(f"Wrong seeded case counts: {counts}")
        report["boundaries"] = _boundary_cases()
        report["case_counts_by_components"] = dict(sorted(counts.items()))
        report["case_count"] = len(report["cases"])
        report["correctness_agreement"] = True
        report["complete"] = True
    except Exception as failure:
        if isinstance(failure, EvaluationFailure):
            current_id, current_table = failure.case_id, failure.table
        report["failure"] = {"case_id": current_id, "reason": f"{type(failure).__name__}: {failure}"}
        if current_table is not None:
            failed_input = {"schema_version": 1, "table_id": f"seed-{args.seed}-{current_id}",
                            **asdict(current_table)}
            failure_path = ROOT / "reports" / "phase4-failing-case.json"
            write_report(failure_path, failed_input)
            report["failure"]["input_path"] = str(failure_path)
    write_report(args.output, report)
    if report["complete"]:
        print(f"Verified {report['case_count']} seeded tables; measured exact and exhaustive searches.")
        print("Measured clean exact cases through 12 components and verified both forced search stops.")
    else:
        print(f"Evaluation failed: {report['failure']['reason']}", file=sys.stderr)
    print(f"Report: {args.output}")
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
