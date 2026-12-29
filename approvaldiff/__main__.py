"""Phase 1 demonstration CLI. Release scanning is added in Phase 2."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from .checker import compare
from .fixtures import load_catalog, load_snapshot
from .models import Adapter, CatalogVersion, Decision, Versions
from .shipping import simulate


def build_demo(fixture_directory: Path, candidate: Adapter) -> dict:
    if candidate not in (Adapter.BROKEN, Adapter.FIXED):
        raise ValueError("Demo candidate must be broken or fixed")
    snapshot = load_snapshot(fixture_directory / "shipping_approvals.json")
    catalogs = {version: load_catalog(fixture_directory / f"catalog_{version.value}.json")
                for version in CatalogVersion}
    for version, catalog in catalogs.items():
        if catalog.version is not version:
            raise ValueError(f"Catalog file does not contain the requested {version.value} version")
    states = (("original", Adapter.ORIGINAL, CatalogVersion.OLD),
              ("code_only", candidate, CatalogVersion.OLD),
              ("data_only", Adapter.ORIGINAL, CatalogVersion.NEW),
              ("both", candidate, CatalogVersion.NEW))
    rows = []
    rejected_actions = 0
    for proposal in snapshot.proposals:
        outcomes = {}
        for state, adapter, catalog_version in states:
            versions = Versions(adapter, catalogs[catalog_version])
            result = simulate(proposal, versions, Decision.APPROVE)
            outcomes[state] = {"adapter": adapter.value, "catalog": catalog_version.value,
                               **asdict(result),
                               "comparison": asdict(compare(proposal.promise,
                                                            Decision.APPROVE, result))}
            rejected_actions += len(simulate(proposal, versions, Decision.REJECT).effects)
        rows.append({"approval_id": proposal.approval_id,
                     "checkpoint_id": proposal.checkpoint_id,
                     "workflow_type": proposal.workflow_type,
                     "tool_arguments": proposal.tool_arguments.as_dict(),
                     "promise": asdict(proposal.promise), "outcomes": outcomes})
    return {"schema_version": 1, "phase": 1, "kind": "simulation_demo",
            "snapshot_id": snapshot.snapshot_id, "candidate": candidate.value,
            "summary": {"requests": len(rows), "approved_outcomes": len(rows) * 4,
                        "rejected_outcomes": len(rows) * 4,
                        "rejected_actions": rejected_actions,
                        "final_mismatches": sum(row["outcomes"]["both"]["comparison"]["status"]
                                                == "mismatch" for row in rows),
                        "final_holds": sum(row["outcomes"]["both"]["comparison"]["status"]
                                          == "hold" for row in rows)},
            "requests": rows}


def _print_table(report: dict) -> None:
    print(f"ApprovalDiff Phase 1 simulation demo (candidate: {report['candidate']})")
    print(f"{'SKU':<10}{'Original':>12}{'Code only':>12}{'Data only':>12}{'Both':>12}")
    for row in report["requests"]:
        cells = []
        for outcome in row["outcomes"].values():
            cells.append(str(outcome["effects"][0]["pieces"]) if outcome["effects"] else "HOLD")
        print(f"{row['tool_arguments']['sku']:<10}" + "".join(f"{cell:>12}" for cell in cells))
    summary = report["summary"]
    print(f"Final mismatches: {summary['final_mismatches']}/{summary['requests']}; "
          f"final holds: {summary['final_holds']}; rejected actions: {summary['rejected_actions']}")
    example = next((row for row in report["requests"] if row["tool_arguments"]["sku"] == "F-12"), None)
    if example is not None:
        print("Saved F-12 arguments (unchanged for every state): "
              + json.dumps(example["tool_arguments"], sort_keys=True))
    print("Simulation only. Exit 0 means the demo completed; this is not a release gate.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline approval safety experiments")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Reproduce the Phase 1 shipping matrix")
    demo.add_argument("--candidate", choices=("broken", "fixed"), default="broken")
    demo.add_argument("--fixtures", type=Path,
                      default=Path(__file__).resolve().parent.parent / "fixtures")
    demo.add_argument("--json", action="store_true", help="Print the complete observed evidence")
    args = parser.parse_args(argv)
    try:
        report = build_demo(args.fixtures, Adapter(args.candidate))
    except (OSError, ValueError) as error:
        print(f"approvaldiff: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_table(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
