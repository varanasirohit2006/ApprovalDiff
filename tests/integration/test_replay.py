from dataclasses import replace
from itertools import product
import json
import socket

import pytest

from approvaldiff.models import Adapter, Decision, Result
from approvaldiff.release import assess
from approvaldiff.replay import ReplayKey, build_manifest, classify, execute, scan, verify
from approvaldiff.report import build_report
from approvaldiff.shipping import simulate


def test_manifest_has_all_48_exact_keys(replay_run):
    manifest = build_manifest(replay_run)
    expected = {(replay_run.run_id, p.checkpoint_id, state, decision)
                for p, state, decision in product(replay_run.snapshot.proposals,
                                                 ((), ("A",), ("B",), ("A", "B")), Decision)}
    assert {(key.run_id, key.checkpoint_id, key.version_set, key.decision)
            for key in manifest.expected_keys} == expected
    assert len(manifest.expected_keys) == len(expected) == 48
    assert build_manifest(replay_run) == manifest
    assert build_manifest(replace(replay_run, candidate=Adapter.BROKEN)).input_digest != manifest.input_digest
    assert build_manifest(replace(replay_run, run_id="another-run")).expected_keys != manifest.expected_keys


def test_canonical_component_order_is_not_a_different_key():
    assert ReplayKey("run", "checkpoint", ("B", "A"), Decision.APPROVE) == ReplayKey(
        "run", "checkpoint", ("A", "B"), Decision.APPROVE)
    with pytest.raises(ValueError, match="Duplicate"):
        ReplayKey("run", "checkpoint", ("A", "A"), Decision.APPROVE)


def test_broken_and_fixed_scans_match_independent_contract(replay_run, expected_dir):
    contract = json.loads((expected_dir / "phase2-contract.json").read_text(encoding="utf-8"))
    for candidate in (Adapter.BROKEN, Adapter.FIXED):
        run = replace(replay_run, candidate=candidate)
        result = scan(run)
        assert result.complete
        assert len(result.rows) == contract["expected_replays"]["two_components"]
        assert {"".join(state.version_set): list(state.unsafe_ids) for state in result.states} == (
            contract[f"{candidate.value}_unsafe_states"])
        report = build_report(run, result, assess(result))
        assert report["summary"]["changed_tool_calls"] == 0
        assert report["summary"]["final_mismatches"] == (4 if candidate is Adapter.BROKEN else 0)
        assert report["summary"]["rejected_actions"] == 0
        if candidate is Adapter.BROKEN:
            assert {item["approval_id"]: {"bits": item["bits"], "label": item["label"]}
                    for item in classify(result)} == contract["broken_classifications"]
        else:
            assert {item["bits"] for item in classify(result)} == {"000", "010"}


def test_equal_count_with_off_path_missing_row_and_duplicate_is_rejected(replay_run):
    manifest = build_manifest(replay_run)
    rows = execute(replay_run, manifest)
    # A,B is safe, but the lost row belongs to the B-only state off that route.
    off_path = next(row for row in rows if row.key.version_set == ("B",))
    changed = tuple(row for row in rows if row is not off_path) + (rows[0],)
    result = verify(replay_run, changed)
    assert len(changed) == len(manifest.expected_keys)
    assert {issue.code for issue in result.issues} >= {"missing_key", "duplicate_key"}
    assert not result.complete
    assert result.states == ()
    assessment = assess(result, ("A", "B"))
    assert assessment.exit_code == 2
    assert assessment.chosen_route is assessment.recommended_route is None


@pytest.mark.parametrize("conflict", [False, True])
def test_duplicate_results_never_become_coverage(conflict, replay_run):
    rows = execute(replay_run, build_manifest(replay_run))
    duplicate = replace(rows[0], result=Result()) if conflict else rows[0]
    result = verify(replay_run, rows + (duplicate,))
    codes = {issue.code for issue in result.issues}
    assert "duplicate_key" in codes
    assert ("conflicting_result" in codes) is conflict
    assert not result.complete


@pytest.mark.parametrize("change", [
    "run", "checkpoint", "component", "decision", "input_digest", "schema",
    "raw_arguments", "promise", "versions", "error", "missing_result"])
def test_stale_corrupt_or_misbound_rows_block_the_run(change, replay_run):
    rows = execute(replay_run, build_manifest(replay_run))
    row = rows[0]
    changes = {
        "run": {"key": replace(row.key, run_id="stale-run")},
        "checkpoint": {"key": replace(row.key, checkpoint_id="unknown")},
        "component": {"key": replace(row.key, version_set=("Z",))},
        "decision": {"key": replace(row.key, decision=Decision.REJECT)},
        "input_digest": {"input_digest": "stale-input"},
        "schema": {"schema_version": True},
        "raw_arguments": {"proposal": replace(row.proposal, tool_arguments=replace(
            row.proposal.tool_arguments, qty=2))},
        "promise": {"proposal": replace(row.proposal, promise=replace(row.proposal.promise, pieces=2))},
        "versions": {"versions": (("A", "unknown"), ("B", "old"))},
        "error": {"error": "TimeoutError: replay deadline exceeded"},
        "missing_result": {"result": None},
    }
    result = verify(replay_run, (replace(row, **changes[change]),) + rows[1:])
    assert not result.complete
    assessment = assess(result)
    assert assessment.exit_code == 2
    report = build_report(replay_run, result, assessment)
    assert report["summary"] is None
    assert report["chosen_route"] is report["recommended_route"] is None
    assert report["coverage"]["complete"] is False
    json.dumps(report)


def test_changed_inputs_with_same_version_names_are_detected(replay_run):
    rows = execute(replay_run, build_manifest(replay_run))
    old, new = replay_run.catalogs
    changed_catalog = replace(new, items=(replace(new.items[0], case_size=99),) + new.items[1:])
    changed_run = replace(replay_run, catalogs=(old, changed_catalog))
    result = verify(changed_run, rows)
    assert {issue.code for issue in result.issues} == {"binding_mismatch"}
    assert not result.complete


def test_tampered_manifest_cannot_redefine_expected_work(replay_run):
    manifest = build_manifest(replay_run)
    rows = execute(replay_run, manifest)
    tampered = replace(manifest, expected_keys=manifest.expected_keys[:-1])
    with pytest.raises(ValueError, match="Manifest"):
        execute(replay_run, tampered)
    verified = verify(replay_run, rows, manifest=tampered)
    assert not verified.complete
    assert "manifest_mismatch" in {issue.code for issue in verified.issues}


def test_workload_bound_is_checked_before_keys_or_execution(replay_run, monkeypatch):
    import approvaldiff.replay as replay

    def forbidden(*args, **kwargs):
        pytest.fail("Work was allocated or executed before the replay limit check")

    monkeypatch.setattr(replay, "ReplayKey", forbidden)
    with pytest.raises(ValueError, match="48 required, limit 47"):
        scan(replace(replay_run, max_replays=47), runner=forbidden)


def test_invalid_result_storage_and_excess_rows_are_errors(replay_run):
    run = replace(replay_run, max_replays=48)
    rows = execute(run, build_manifest(run))
    with pytest.raises(ValueError, match="immutable tuple"):
        verify(run, list(rows))
    with pytest.raises(ValueError, match="Result limit"):
        verify(run, rows + (rows[0],))
    result = verify(run, (None,) + rows[1:])
    assert not result.complete
    assert {issue.code for issue in result.issues} == {"invalid_row", "missing_key"}


def test_isolated_copies_and_recorders_do_not_cross_replays(replay_run, monkeypatch):
    proposals, versions_seen, recorders = [], [], []
    before = repr(replay_run)

    def runner(proposal, versions, decision, *, recorder):
        proposals.append(proposal)
        versions_seen.append(versions)
        recorders.append(recorder)
        assert not recorder.effects
        return simulate(proposal, versions, decision, recorder=recorder)

    def forbidden_network(*args, **kwargs):
        pytest.fail("Replay attempted network access")

    monkeypatch.setattr(socket, "socket", forbidden_network)
    monkeypatch.setattr(socket, "create_connection", forbidden_network)
    result = scan(replay_run, runner=runner)
    assert result.complete
    assert len({id(p) for p in proposals}) == 48
    assert len({id(v) for v in versions_seen}) == 48
    assert len({id(recorder) for recorder in recorders}) == 48
    assert repr(replay_run) == before
    assert verify(replay_run, tuple(reversed(result.rows))).states == result.states


def test_exception_after_attempted_action_preserves_evidence_and_blocks(replay_run):
    def runner(proposal, versions, decision, *, recorder):
        result = simulate(proposal, versions, decision, recorder=recorder)
        if decision is Decision.APPROVE:
            raise TimeoutError("Failure after recording an attempted shipment")
        return result

    result = scan(replay_run, runner=runner)
    assert len(result.rows) == 48
    assert not result.complete
    assert all(len(row.result.effects) == 1 and row.error.startswith("TimeoutError")
               for row in result.rows if row.key.decision is Decision.APPROVE)
    report = build_report(replay_run, result, assess(result))
    assert report["gate"]["exit_code"] == 2
    assert sum(len(row["result"]["effects"]) for row in report["replays"]) == 24
    assert report["chosen_route"] is None


def test_attempted_actions_cannot_be_omitted_from_return_value(replay_run):
    def runner(proposal, versions, decision, *, recorder):
        simulate(proposal, versions, decision, recorder=recorder)
        return Result()

    result = scan(replay_run, runner=runner)
    assert not result.complete
    assert any("recorded attempted actions" in issue.reason for issue in result.issues)
    assert sum(len(row.result.effects) for row in result.rows) == 24


def test_simulator_input_mutation_is_an_error_and_does_not_change_snapshot(replay_run):
    before = repr(replay_run.snapshot)

    def runner(proposal, versions, decision, *, recorder):
        result = simulate(proposal, versions, decision, recorder=recorder)
        object.__setattr__(proposal.tool_arguments, "qty", 99)
        return result

    result = scan(replay_run, runner=runner)
    assert not result.complete
    assert repr(replay_run.snapshot) == before
    assert assess(result).exit_code == 2


def test_partial_report_preserves_known_differences_without_returning_a_route(replay_run):
    run = replace(replay_run, candidate=Adapter.BROKEN)
    rows = execute(run, build_manifest(run))
    result = verify(run, rows[:-1])
    report = build_report(run, result, assess(result))
    finding = next(row for row in report["replays"]
                   if row["proposal"]["approval_id"] == "approval-F-12"
                   and row["key"]["version_set"] == ("A",)
                   and row["key"]["decision"] == "approve")
    assert finding["comparison"]["status"] == "mismatch"
    assert finding["comparison"]["differences"][0] == {
        "field": "effects[0].pieces", "expected": 1, "observed": 12}
    assert report["coverage"]["complete"] is False
    assert report["gate"]["exit_code"] == 2
    assert report["summary"] is report["chosen_route"] is report["recommended_route"] is None
