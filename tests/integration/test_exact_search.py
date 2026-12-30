from dataclasses import replace

from approvaldiff.models import Decision, Result
from approvaldiff.release import assess
from approvaldiff.replay import build_manifest, execute, scan, verify
from approvaldiff.report import build_report


def test_exact_limit_blocks_verified_scan_with_diagnostics_and_no_route(replay_run):
    verified = scan(replay_run)
    assessment = assess(verified, max_transitions=1)
    report = build_report(replay_run, verified, assessment)
    assert report["gate"]["exit_code"] == 2
    assert report["coverage"]["complete"] is True
    assert report["chosen_route"] is report["recommended_route"] is report["optimization"] is None
    assert report["search_failure"]["complete"] is report["search_failure"]["optimal"] is False
    assert report["search_failure"]["search_stats"]["extensions"] == 1


def test_persistent_exposure_retains_all_three_field_level_reasons(replay_run, carriers):
    run = replace(replay_run, carriers=carriers)
    rows = list(execute(run, build_manifest(run)))
    path_states = (("A",), ("A", "B"), ("A", "B", "C"))
    # Endpoints must remain safe: use four components in the planner tests; for
    # replay evidence use three exposed nonfinal states on the two possible routes.
    exposed = (("A",), ("B",), ("A", "B"))
    for i, row in enumerate(rows):
        if (row.proposal.approval_id == "approval-SOLO" and row.key.decision is Decision.APPROVE
                and row.key.version_set in exposed):
            effect = replace(row.result.effects[0], destination="Wrong")
            rows[i] = replace(row, result=Result(effects=(effect,)))
    verified = verify(run, tuple(rows))
    assert verified.endpoints_safe
    assessment = assess(verified, ("A", "B", "C"))
    report = build_report(run, verified, assessment, requested_order=("A", "B", "C"))
    assert report["chosen_route"]["held_ids"] == ("approval-SOLO",)
    findings = [f for state in report["states"] for f in state["findings"]
                if f["approval_id"] == "approval-SOLO"]
    assert len(findings) == 3
    assert all(f["comparison"]["differences"][0]["field"] == "effects[0].destination" for f in findings)
    assert [step["version_set"] for step in report["chosen_route"]["steps"]] == list(path_states)
