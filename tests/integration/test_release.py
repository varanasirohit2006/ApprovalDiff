from dataclasses import replace
from itertools import permutations
import json

import pytest

from approvaldiff.models import Adapter, Decision, EffectRecorder, Result, Unit
from approvaldiff.release import assess
from approvaldiff.replay import build_manifest, execute, scan, verify
from approvaldiff.shipping import simulate


def test_selected_catalog_first_order_blocks_even_with_a_safe_recommendation(replay_run):
    result = scan(replay_run)
    assessment = assess(result, ("B", "A"))
    assert assessment.exit_code == 1
    assert assessment.chosen_route.order == ("B", "A")
    assert assessment.chosen_route.held_ids == ("approval-B-24", "approval-S-06")
    assert assessment.chosen_route.steps[0].newly_held_ids == assessment.chosen_route.held_ids
    assert not assessment.chosen_route.steps[1].newly_held_ids
    assert assessment.recommended_route.order == ("A", "B")
    assert assessment.recommended_route.hold_count == 0
    assert assess(result, ("A", "B")).exit_code == 0


def test_rollback_restores_catalog_before_old_adapter(replay_run):
    result = scan(replay_run)
    safe = assess(result, ("B", "A"), direction="rollback")
    assert safe.exit_code == 0
    assert [step.version_set for step in safe.chosen_route.steps] == [("A",), ()]
    blocked = assess(result, ("A", "B"), direction="rollback")
    assert blocked.exit_code == 1
    assert blocked.chosen_route.held_ids == ("approval-B-24", "approval-S-06")
    assert blocked.recommended_route.order == ("B", "A")


def test_carrier_integration_generates_96_results_and_exact_safe_orders(replay_run, carriers, expected_dir):
    contract = json.loads((expected_dir / "phase2-contract.json").read_text(encoding="utf-8"))
    run = replace(replay_run, carriers=carriers)
    result = scan(run)
    assert result.complete and result.endpoints_safe
    assert len(result.rows) == contract["expected_replays"]["three_components"]
    assert {"".join(state.version_set): list(state.unsafe_ids) for state in result.states} == (
        contract["carrier_fixed_unsafe_states"])
    for direction in ("forward", "rollback"):
        safe_orders = [list(order) for order in permutations(("A", "B", "C"))
                       if assess(result, order, direction=direction).exit_code == 0]
        assert safe_orders == contract[f"carrier_{direction}_zero_hold_orders"]
    blocked = assess(result, ("B", "C", "A"))
    assert blocked.chosen_route.hold_count == 3
    assert [step.newly_held_ids for step in blocked.chosen_route.steps] == [
        ("approval-B-24", "approval-S-06"), ("approval-F-12",), ()]


def test_carrier_honors_explicit_units_and_fixed_adapter(filter_proposal, catalogs, carriers):
    from approvaldiff.models import Versions
    versions = Versions(Adapter.ORIGINAL, catalogs["old"], carriers[1])
    assert simulate(filter_proposal, versions).effects[0].pieces == 12
    explicit = replace(filter_proposal, tool_arguments=replace(
        filter_proposal.tool_arguments, unit=Unit.PIECE))
    assert simulate(explicit, versions).effects[0].pieces == 1
    assert simulate(filter_proposal, replace(versions, adapter=Adapter.FIXED)).effects[0].pieces == 1


@pytest.mark.parametrize("endpoint", ["baseline", "final"])
def test_unsafe_endpoint_never_returns_a_route(endpoint, replay_run):
    manifest = build_manifest(replay_run)
    rows = list(execute(replay_run, manifest))
    active = () if endpoint == "baseline" else ("A", "B")
    index = next(i for i, row in enumerate(rows)
                 if row.key.version_set == active and row.key.decision is Decision.APPROVE)
    row = rows[index]
    effect = replace(row.result.effects[0], destination="Home-Wrong")
    rows[index] = replace(row, result=Result(effects=(effect,)))
    result = verify(replay_run, tuple(rows))
    assert result.complete
    assert not result.endpoints_safe
    assessment = assess(result)
    assert assessment.exit_code == 1
    assert assessment.chosen_route is assessment.recommended_route is None


def test_missing_business_data_holds_and_unsafe_final_prevents_a_route(replay_run):
    old, new = replay_run.catalogs
    missing = replace(new, items=tuple(item for item in new.items if item.sku != "F-12"))
    result = scan(replace(replay_run, catalogs=(old, missing)))
    assert result.complete
    assert result.state(("A", "B")).unsafe_ids == ("approval-F-12",)
    assert result.state(("A", "B")).findings[0].comparison.status == "hold"
    assert assess(result).chosen_route is None
    assert assess(result).exit_code == 1


def test_known_intermediate_hold_counts_towards_route_cost(replay_run):
    old, new = replay_run.catalogs
    items = tuple(replace(item, available_units=(Unit.PIECE,)) if item.sku == "S-06" else item
                  for item in new.items)
    result = scan(replace(replay_run, catalogs=(old, replace(new, items=items))))
    assert result.complete and result.endpoints_safe
    held = next(finding for finding in result.state(("B",)).findings
                if finding.approval_id == "approval-S-06")
    assert held.comparison.status == "hold"
    assert "Unavailable unit" in held.comparison.reason
    assert assess(result, ("B", "A")).chosen_route.hold_count == 2
    assert assess(result, ("A", "B")).exit_code == 0


@pytest.mark.parametrize("fault", ["duplicate_action", "wrong_field", "reject_write"])
def test_recorded_action_faults_are_compared_without_being_hidden(fault, replay_run):
    def runner(proposal, versions, decision, *, recorder):
        result = simulate(proposal, versions, decision, recorder=recorder)
        if proposal.tool_arguments.sku != "SOLO":
            return result
        if fault == "reject_write" and decision is Decision.REJECT:
            action = simulate(proposal, versions, Decision.APPROVE, recorder=EffectRecorder()).effects[0]
            recorder.append(action)
        elif decision is Decision.APPROVE and fault == "duplicate_action":
            recorder.append(result.effects[0])
        elif decision is Decision.APPROVE and fault == "wrong_field":
            # Record an additional attempted action with a different destination.
            recorder.append(replace(result.effects[0], destination="Home-Wrong"))
        return Result(effects=recorder.effects)

    result = scan(replay_run, runner=runner)
    assert result.complete
    assert "approval-SOLO" in result.state(()).unsafe_ids
    assert assess(result).exit_code == 1
    findings = [f for f in result.state(()).findings if f.approval_id == "approval-SOLO"]
    assert all(f.comparison.status == "mismatch" for f in findings)
    if fault == "reject_write":
        assert findings[0].key.decision is Decision.REJECT
    if fault == "wrong_field":
        assert "effects[1].destination" in {d.field for d in findings[0].comparison.differences}


@pytest.mark.parametrize("order", [("A",), ("A", "A"), ("A", "Z"), ("A", "B", "C"), "A,B"])
def test_invalid_selected_order_is_an_error(order, replay_run):
    with pytest.raises(ValueError, match="each component exactly once"):
        assess(scan(replay_run), order)


def test_positive_hold_optimum_is_recommended_but_still_blocks(replay_run):
    from approvaldiff.report import build_report
    rows = list(execute(replay_run, build_manifest(replay_run)))
    index = next(i for i, row in enumerate(rows)
                 if row.key.version_set == ("A",) and row.key.decision is Decision.APPROVE)
    row = rows[index]
    rows[index] = replace(row, result=Result(effects=(replace(row.result.effects[0], pieces=99),)))
    verified = verify(replay_run, tuple(rows))
    assert verified.endpoints_safe
    assessment = assess(verified)
    assert assessment.exit_code == 1
    assert assessment.chosen_route is not None
    assert assessment.recommended_route.order == ("A", "B")
    assert assessment.recommended_route.held_ids == ("approval-B-24",)
    assert assessment.optimization.method == "exact"
    assert assessment.optimization.stats.states_processed == 4
    report = build_report(replay_run, verified, assessment)
    assert report["order_source"] == "optimal_recommendation"
    assert report["optimization"]["minimum_hold_count"] == 1
    assert report["optimization"]["optimal"] is True
