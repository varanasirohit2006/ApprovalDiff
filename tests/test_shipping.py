from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path

import pytest

from approvaldiff.checker import compare
from approvaldiff.models import Adapter, Decision, Unit, Versions
from approvaldiff.shipping import simulate


# Independent expected values transcribed from the brief, never from the simulator.
MATRIX = json.loads((Path(__file__).resolve().parents[1] /
                     "fixtures/expected/shipping_matrix.json").read_text(encoding="utf-8"))
STATES = (("original", False, "old"), ("code_only", True, "old"),
          ("data_only", False, "new"), ("both", True, "new"))


@pytest.mark.parametrize("candidate", [Adapter.BROKEN, Adapter.FIXED])
@pytest.mark.parametrize("state_index,state", tuple(enumerate(STATES)))
@pytest.mark.parametrize("sku", MATRIX["broken"])
def test_all_approved_outcomes_match_independent_table(
        candidate, state_index, state, sku, snapshot, catalogs):
    _, new_code, catalog_version = state
    proposal = next(p for p in snapshot.proposals if p.tool_arguments.sku == sku)
    adapter = candidate if new_code else Adapter.ORIGINAL
    result = simulate(proposal, Versions(adapter, catalogs[catalog_version]), Decision.APPROVE)
    assert result.hold_reason is None
    assert len(result.effects) == 1
    effect = result.effects[0]
    assert effect.pieces == MATRIX[candidate.value][sku][state_index]
    assert (effect.action_type, effect.order, effect.sku, effect.destination) == (
        "create_replacement", proposal.promise.order, sku, proposal.promise.destination)


@pytest.mark.parametrize("adapter", list(Adapter))
@pytest.mark.parametrize("catalog_version", ["old", "new"])
def test_every_rejection_emits_no_action(adapter, catalog_version, snapshot, catalogs):
    for proposal in snapshot.proposals:
        result = simulate(proposal, Versions(adapter, catalogs[catalog_version]), Decision.REJECT)
        assert result.effects == ()
        assert result.hold_reason is None
        assert compare(proposal.promise, Decision.REJECT, result).status == "match"


def test_one_filter_becomes_twelve_with_identical_arguments(filter_proposal, catalogs):
    before = filter_proposal.tool_arguments.as_dict()
    original = simulate(filter_proposal, Versions(Adapter.ORIGINAL, catalogs["old"]))
    broken = simulate(filter_proposal, Versions(Adapter.BROKEN, catalogs["old"]))
    assert before == {"order": "DEMO-F-12", "sku": "F-12",
                      "qty": 1, "destination": "Home-A"}
    assert filter_proposal.tool_arguments.as_dict() == before
    assert original.effects[0].pieces == 1
    assert broken.effects[0].pieces == 12
    finding = compare(filter_proposal.promise, Decision.APPROVE, broken)
    assert finding.status == "mismatch"
    assert [(d.field, d.expected, d.observed) for d in finding.differences] == [
        ("effects[0].pieces", 1, 12)]


@pytest.mark.parametrize("adapter", list(Adapter))
def test_missing_sku_holds_approval_but_rejection_still_does_nothing(
        adapter, filter_proposal, catalogs):
    catalog = replace(catalogs["old"], items=())
    versions = Versions(adapter, catalog)
    result = simulate(filter_proposal, versions)
    assert result.effects == ()
    assert result.hold_reason == "Missing SKU: F-12"
    assert compare(filter_proposal.promise, Decision.APPROVE, result).status == "hold"
    assert simulate(filter_proposal, versions, Decision.REJECT).hold_reason is None


def test_fixed_adapter_holds_when_pieces_unavailable(filter_proposal, catalogs):
    item = replace(catalogs["new"].lookup("F-12"), available_units=(Unit.CASE,))
    catalog = replace(catalogs["new"], items=(item,))
    result = simulate(filter_proposal, Versions(Adapter.FIXED, catalog))
    assert result.effects == ()
    assert result.hold_reason == "Unavailable unit 'piece' for SKU: F-12"


def test_broken_adapter_does_not_fallback_when_case_unavailable(filter_proposal, catalogs):
    item = replace(catalogs["old"].lookup("F-12"), available_units=(Unit.PIECE,))
    catalog = replace(catalogs["old"], items=(item,))
    result = simulate(filter_proposal, Versions(Adapter.BROKEN, catalog))
    assert result.effects == ()
    assert "Unavailable unit 'case'" in result.hold_reason


@pytest.mark.parametrize("adapter", [Adapter.ORIGINAL, Adapter.BROKEN])
def test_explicit_piece_unit_is_honored(adapter, filter_proposal, catalogs):
    proposal = replace(filter_proposal, tool_arguments=replace(
        filter_proposal.tool_arguments, unit=Unit.PIECE))
    result = simulate(proposal, Versions(adapter, catalogs["new"]))
    assert result.effects[0].pieces == 1
    assert result.effects[0].resolved_unit is Unit.PIECE


def test_fixed_adapter_uses_reviewed_pieces_for_explicit_case_call(filter_proposal, catalogs):
    proposal = replace(filter_proposal,
                       tool_arguments=replace(filter_proposal.tool_arguments, unit=Unit.CASE),
                       promise=replace(filter_proposal.promise, pieces=12))
    result = simulate(proposal, Versions(Adapter.FIXED, catalogs["new"]))
    assert result.effects[0].pieces == 12
    assert result.effects[0].resolved_unit is Unit.PIECE
    assert proposal.tool_arguments.as_dict()["unit"] == "case"


def test_inputs_and_results_are_isolated_and_immutable(snapshot, catalogs):
    before = repr((snapshot, catalogs))
    for proposal in snapshot.proposals:
        for adapter in Adapter:
            for catalog in catalogs.values():
                versions = Versions(adapter, catalog)
                first = simulate(proposal, versions)
                assert simulate(proposal, versions, Decision.REJECT).effects == ()
                assert simulate(proposal, versions) == first
                assert first is not simulate(proposal, versions)
    assert repr((snapshot, catalogs)) == before
    with pytest.raises(FrozenInstanceError):
        snapshot.proposals[0].tool_arguments.qty = 99


@pytest.mark.parametrize("decision", ["approve", "reject", "yes", True, None])
def test_unknown_or_unparsed_decision_is_an_error(decision, filter_proposal, catalogs):
    with pytest.raises(ValueError, match="decision"):
        simulate(filter_proposal, Versions(Adapter.ORIGINAL, catalogs["old"]), decision)
