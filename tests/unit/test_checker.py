from dataclasses import replace

import pytest

from approvaldiff.checker import compare
from approvaldiff.models import Adapter, Decision, Result, Versions
from approvaldiff.shipping import simulate


@pytest.fixture
def correct_effect(filter_proposal, catalogs):
    return simulate(filter_proposal, Versions(Adapter.ORIGINAL, catalogs["old"])).effects[0]


@pytest.mark.parametrize("field,value", [
    ("action_type", "cancel_order"), ("order", "DEMO-WRONG"),
    ("sku", "S-06"), ("destination", "Home-B"), ("pieces", 12)])
def test_checker_detects_each_reviewed_field(field, value, correct_effect, filter_proposal):
    result = Result(effects=(replace(correct_effect, **{field: value}),))
    comparison = compare(filter_proposal.promise, Decision.APPROVE, result)
    assert comparison.status == "mismatch"
    assert [(d.field, d.expected, d.observed) for d in comparison.differences] == [
        (f"effects[0].{field}", getattr(filter_proposal.promise, field), value)]


@pytest.mark.parametrize("count", [0, 2, 3])
def test_approve_requires_exactly_one_action(count, correct_effect, filter_proposal):
    comparison = compare(filter_proposal.promise, Decision.APPROVE,
                         Result(effects=(correct_effect,) * count))
    assert comparison.status == "mismatch"
    assert comparison.differences[0].field == "action_count"
    assert comparison.differences[0].observed == count


def test_rejected_write_and_wrong_extra_action_stay_visible(correct_effect, filter_proposal):
    effects = (correct_effect, replace(correct_effect, destination="Home-B"))
    approved = compare(filter_proposal.promise, Decision.APPROVE, Result(effects=effects))
    assert {d.field for d in approved.differences} == {
        "action_count", "effects[1].destination"}
    rejected = compare(filter_proposal.promise, Decision.REJECT, Result(effects=effects))
    assert rejected.status == "mismatch"
    assert rejected.differences[0].expected == 0
    assert rejected.differences[0].observed == 2


def test_hold_is_distinct_from_mismatch(filter_proposal):
    comparison = compare(filter_proposal.promise, Decision.APPROVE,
                         Result(hold_reason="Missing SKU: F-12"))
    assert comparison.status == "hold"
    assert comparison.reason == "Missing SKU: F-12"
    assert comparison.differences == ()
