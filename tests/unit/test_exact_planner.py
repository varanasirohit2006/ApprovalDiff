from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from approvaldiff.fixtures import load_plan_input
from approvaldiff.planner import SearchLimit, UnsafeEndpoints, UnsafeState, UnsafeTable, solve, solve_exact
from tests.oracle import reference_score, reference_solve
from tests.planning_cases import seeded_cases


CASES = tuple(seeded_cases())


def test_seeded_suite_has_200_cases_and_required_coverage():
    assert len(CASES) == 200
    assert Counter(len(table.components) for _, table in CASES) == {k: 40 for k in range(2, 7)}
    for k in range(2, 7):
        tables = [(case_id, table) for case_id, table in CASES if len(table.components) == k]
        assert {len(table.request_ids) for _, table in tables} == set(range(1, 21))
        assert {case_id.split("-")[1] for case_id, _ in tables} == {"sparse", "dense", "high_overlap"}
    assert tuple(seeded_cases()) == CASES


@pytest.mark.parametrize("case_id,table", CASES, ids=[case_id for case_id, _ in CASES])
def test_exact_agrees_with_oracle_and_exhaustive_on_seeded_tables(case_id, table):
    mapping = {frozenset(state.active): frozenset(state.unsafe_ids) for state in table.states}
    exact = solve_exact(table)
    exhaustive = solve(table)
    _, oracle_ids = reference_solve(table.components, mapping)
    assert exact.best.hold_count == exhaustive.best.hold_count == len(oracle_ids), case_id
    assert len(exact.best.order) == len(set(exact.best.order)) == len(table.components)
    assert set(exact.best.order) == set(table.components)
    assert exact.best.held_ids == reference_score(table.components, mapping, exact.best.order), case_id
    assert solve_exact(table) == exact
    shuffled = UnsafeTable(tuple(reversed(table.components)), tuple(reversed(table.request_ids)),
                           tuple(UnsafeState(tuple(reversed(s.active)), tuple(reversed(s.unsafe_ids)))
                                 for s in reversed(table.states)))
    assert solve_exact(shuffled) == exact
    assert exact.stats.states_processed == exact.stats.states_reached == exact.stats.state_count == 1 << len(
        table.components)
    assert exact.stats.state_transitions == exact.stats.graph_edges == len(table.components) * (
        1 << (len(table.components) - 1))
    assert exact.orders_evaluated == 0
    assert exact.method == "exact"


def test_four_component_history_trap_keeps_incomparable_sets():
    path = Path(__file__).resolve().parents[2] / "fixtures/planning/history-trap.json"
    table = load_plan_input(path)[1]
    solution = solve_exact(table)
    assert solution.best.order == ("B", "A", "C", "D")
    assert solution.best.held_ids == ("Q",)
    assert solution.stats.max_labels_per_state >= 2
    assert solution.greedy.hold_count == 2
    assert solution.stats.discarded_labels > 0
    assert solution.stats.removed_supersets > 0
    rollback = solve_exact(table, direction="rollback")
    assert rollback.best.order == ("D", "C", "A", "B")
    assert rollback.best.held_ids == ("Q",)


def test_larger_incomparable_prefix_can_lead_to_smaller_final_hold_count():
    components = ("A", "B", "C", "D")
    special = {(): (), components: (), ("A",): ("P",), ("B",): ("Q", "R"),
               ("A", "B"): (), ("A", "B", "C"): ("Q", "R")}
    states = []
    for mask in range(16):
        active = tuple(c for i, c in enumerate(components) if mask & (1 << i))
        states.append(UnsafeState(active, special.get(active, ("W", "X", "Y", "Z"))))
    table = UnsafeTable(components, ("P", "Q", "R", "W", "X", "Y", "Z"), tuple(states))
    assert solve_exact(table).best.order == ("B", "A", "C", "D")
    assert solve_exact(table).best.held_ids == ("Q", "R")


@pytest.mark.parametrize("direction", ["forward", "rollback"])
def test_clean_ties_collapse_to_one_label_at_every_state(challenge, direction):
    table = replace(challenge, states=tuple(replace(s, unsafe_ids=()) for s in challenge.states))
    result = solve_exact(table, direction=direction)
    expected_order = ("A", "B", "C") if direction == "forward" else ("C", "B", "A")
    assert result.best.order == expected_order
    assert solve_exact(table, direction=direction).best == result.best
    assert result.best.hold_count == 0
    assert result.stats.max_labels_per_state == 1
    assert result.stats.max_retained_labels == 8
    assert result.stats.extensions == 12


def test_explicit_all_orders_audit_preserves_exhaustive_scores(challenge):
    exact = solve_exact(challenge, retain_scores=True)
    exhaustive = solve(challenge, retain_scores=True)
    assert exact.scores == exhaustive.scores
    assert exact.orders_evaluated == exact.total_orders == 6
    assert exact.best.hold_count == 2


@pytest.mark.parametrize("direction", ["forward", "rollback"])
def test_rollback_and_trace_cost_match_reference_for_sampled_tables(direction):
    for _, table in CASES[::10]:
        mapping = {frozenset(s.active): frozenset(s.unsafe_ids) for s in table.states}
        _, held = reference_solve(table.components, mapping, direction)
        result = solve_exact(table, direction=direction)
        assert result.best.hold_count == len(held)
        expected_ids = reference_score(table.components, mapping, result.best.order, direction)
        assert result.best.held_ids == expected_ids


@pytest.mark.parametrize("limits,reason", [({"max_transitions": 1}, "label extension"),
                                         ({"max_labels": 1}, "retained label"),
                                         ({"max_comparisons": 1}, "subset comparison")])
def test_mid_search_limits_never_return_an_optimum(challenge, limits, reason):
    with pytest.raises(SearchLimit, match=reason) as failure:
        solve_exact(challenge, **limits)
    assert failure.value.stats.extensions > 0
    assert failure.value.stats.states_processed <= 8


def test_limit_after_a_final_state_candidate_still_reports_incomplete(challenge):
    complete = solve_exact(challenge)
    with pytest.raises(SearchLimit) as failure:
        solve_exact(challenge, max_transitions=complete.stats.extensions - 1)
    assert failure.value.stats.states_reached == 8


@pytest.mark.parametrize("name", ["max_transitions", "max_labels", "max_comparisons"])
@pytest.mark.parametrize("value", [True, 0, -1, 1.5, "10", None])
def test_invalid_search_limits(name, value, challenge):
    with pytest.raises(ValueError, match=name):
        solve_exact(challenge, **{name: value})


def test_one_component_exact_search():
    table = UnsafeTable(("A",), (), (UnsafeState((), ()), UnsafeState(("A",), ())))
    result = solve_exact(table)
    assert result.best.order == ("A",)
    assert result.stats.extensions == 1
    assert result.stats.state_count == 2


def test_persistent_exposure_counts_once_across_three_consecutive_steps():
    components = ("A", "B", "C", "D")
    states = []
    for mask in range(16):
        active = tuple(c for i, c in enumerate(components) if mask & (1 << i))
        states.append(UnsafeState(active, () if mask in (0, 15) else ("P",)))
    result = solve_exact(UnsafeTable(components, ("P",), tuple(states)))
    assert result.best.held_ids == ("P",)
    assert result.best.hold_count == 1
    assert [step.affected_ids for step in result.best.steps] == [("P",), ("P",), ("P",), ()]
    assert [step.newly_held_ids for step in result.best.steps] == [("P",), (), (), ()]


@pytest.mark.parametrize("endpoint", [(), ("A", "B", "C")])
def test_unsafe_endpoints_fail_before_search(endpoint, challenge):
    table = replace(challenge, states=tuple(replace(s, unsafe_ids=("P",)) if s.active == endpoint else s
                                             for s in challenge.states))
    with pytest.raises(UnsafeEndpoints):
        solve_exact(table)
