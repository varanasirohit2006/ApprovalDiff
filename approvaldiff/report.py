"""JSON evidence reports and atomic writes for completed or failed scans."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .checker import compare
from .models import Decision, Proposal
from .release import Assessment
from .replay import ReplayKey, ReplayRow, ReplayRun, VerifiedScan, classify


OPERATOR_REQUIREMENTS = (
    "Pin this approval snapshot; pause new approvals or route them to a separate batch.",
    "Apply one component at a time; verify worker drain, active versions and data propagation.",
    "Stop and rescan if candidate, inputs or observed worker versions change.",
    "If holds are required, stop automatic promotion; verify isolation before supervised rollout.",
    "Recheck held requests before release and obtain a fresh review when terms cannot be honored.",
)


def _row_data(row: ReplayRow, verified: bool) -> dict:
    data = asdict(row)
    if isinstance(row.proposal, Proposal):
        # dataclasses.asdict would turn an omitted raw unit into unit=null.
        data["proposal"]["tool_arguments"] = row.proposal.tool_arguments.as_dict()
    comparison = compare(row.proposal.promise, row.key.decision, row.result) if verified else None
    data["comparison"] = asdict(comparison) if comparison is not None else None
    return data


def _route_data(route) -> dict | None:
    return {**asdict(route), "hold_count": route.hold_count} if route is not None else None


def build_report(run: ReplayRun, scan_result: VerifiedScan, assessment: Assessment, *,
                 requested_order: tuple[str, ...] | None = None, direction: str = "forward") -> dict:
    manifest = scan_result.manifest
    issues = scan_result.issues
    invalid_keys = {issue.key for issue in issues if issue.key is not None}
    expected_keys = set(manifest.expected_keys)
    replay_data = []
    for row in scan_result.rows:
        if not isinstance(row, ReplayRow):
            replay_data.append({"error": "Unreadable replay row"})
            continue
        verified = (isinstance(row.key, ReplayKey) and row.key in expected_keys
                    and row.key not in invalid_keys)
        replay_data.append(_row_data(row, verified))
    summary = None
    endpoints = None
    if scan_result.complete:
        final_findings = scan_result.states[-1].findings
        baseline_arguments = {p.approval_id: p.tool_arguments for p in run.snapshot.proposals}
        summary = {"requests": len(run.snapshot.proposals),
                   "changed_tool_calls": len({row.proposal.approval_id for row in scan_result.rows
                                              if row.proposal.tool_arguments !=
                                              baseline_arguments[row.proposal.approval_id]}),
                   "final_mismatches": len({finding.approval_id for finding in final_findings
                                            if finding.comparison.status == "mismatch"}),
                   "final_holds": len({finding.approval_id for finding in final_findings
                                       if finding.comparison.status == "hold"}),
                   "rejected_actions": sum(len(row.result.effects) for row in scan_result.rows
                                           if row.key.decision is Decision.REJECT)}
        endpoints = {"baseline": asdict(scan_result.states[0]), "final": asdict(scan_result.states[-1]),
                     "safe": scan_result.endpoints_safe}
    component_versions = {"A": {"old": "original", "new": run.candidate.value},
                          "B": {"old": run.catalogs[0].version.value, "new": run.catalogs[1].version.value}}
    if run.carriers:
        component_versions["C"] = {"old": run.carriers[0].version.value, "new": run.carriers[1].version.value}
    return {"schema_version": 1, "kind": "replay_scan", "run_id": manifest.run_id,
            "snapshot_id": manifest.snapshot_id, "snapshot_digest": manifest.snapshot_digest,
            "input_digest": manifest.input_digest, "candidate": manifest.candidate.value,
            "components": manifest.components, "component_versions": component_versions,
            "coverage": {"expected": len(manifest.expected_keys), "received": len(scan_result.rows),
                         "complete": scan_result.complete,
                         "missing_keys": [asdict(i.key) for i in issues if i.code == "missing_key"],
                         "extra_keys": [asdict(i.key) for i in issues if i.code == "extra_key"],
                         "duplicate_keys": [asdict(i.key) for i in issues if i.code == "duplicate_key"],
                         "issues": [asdict(issue) for issue in issues]},
            "summary": summary, "endpoints": endpoints, "classifications": classify(scan_result),
            "classification_scope": "A and B with C old when present; baseline must be clean",
            "states": [asdict(state) for state in scan_result.states],
            "requested_order": requested_order, "direction": direction,
            "order_source": ("requested" if requested_order is not None else
                             "zero_hold_recommendation" if assessment.recommended_route is not None else
                             "alphabetical_evaluation" if assessment.chosen_route is not None else None),
            "chosen_route": _route_data(assessment.chosen_route),
            "recommended_route": _route_data(assessment.recommended_route),
            "gate": {"decision": assessment.decision, "reason": assessment.reason,
                     "exit_code": assessment.exit_code, "scope": "offline_preflight",
                     "operator_requirements": OPERATOR_REQUIREMENTS},
            "replays": replay_data}


def error_report(*, run_id: str, candidate: str, reason: str,
                 requested_order: tuple[str, ...] | None, direction: str) -> dict:
    return {"schema_version": 1, "kind": "replay_scan_error", "run_id": run_id,
            "candidate": candidate, "requested_order": requested_order, "direction": direction,
            "coverage": {"expected": None, "received": 0, "complete": False},
            "summary": None, "chosen_route": None, "recommended_route": None,
            "gate": {"decision": "error", "exit_code": 2, "reason": reason, "scope": "offline_preflight"}}


def write_report(path: Path, report: dict) -> None:
    payload = json.dumps(report, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                dir=path.parent, prefix=".approvaldiff-", suffix=".tmp",
                                delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
