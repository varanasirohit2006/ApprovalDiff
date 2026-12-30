from dataclasses import FrozenInstanceError, replace
from math import factorial
import random

import pytest

from approvaldiff.planner import UnsafeEndpoints, UnsafeState, UnsafeTable, score, solve
from tests.oracle import reference_score, reference_solve


def test_all_six_scores_match_handwritten_expectations(challenge, challenge_expected):
    solution = solve(challenge, retain_scores=True)
    assert solution.orders_evaluated == solution.total_orders == factorial(3)
    assert [{"order": list(route.order), "held_ids": list(route.held_ids), "hold_count": route.hold_count}
            for route in solution.scores] == challenge_expected["scores"]
    assert list(solution.best.order) == challenge_expected["best"]["order"]
    assert list(solution.best.held_ids) == challenge_expected["best"]["held_ids"]
    assert solution.best.hold_count == 2
    assert list(solution.greedy.order) == challenge_expected["greedy"]["order"]
    assert solution.greedy.hold_count == 3


def test_repeated_exposure_counts_once_and_both_steps_stay_visible(challenge):
    route = score(("B", "A", "C"), challenge)
    assert [step.version_set for step in route.steps] == [("B",), ("A", "B"), ("A", "B", "C")]
    assert [step.affected_ids for step in route.steps] == [("Q", "R"), ("Q", "R"), ()]
    assert [step.newly_held_ids for step in route.steps] == [("Q", "R"), (), ()]
    assert route.held_ids == ("Q", "R")
    assert route.hold_count == 2


def test_sorted_ties_are_deterministic_even_when_all_input_order_changes(challenge):
    shuffled = UnsafeTable(tuple(reversed(challenge.components)), tuple(reversed(challenge.request_ids)),
                           tuple(UnsafeState(tuple(reversed(s.active)), tuple(reversed(s.unsafe_ids)))
                                 for s in reversed(challenge.states)))
    assert solve(shuffled, retain_scores=True) == solve(challenge, retain_scores=True)
    clean = replace(challenge, states=tuple(replace(state, unsafe_ids=()) for state in challenge.states))
    result = solve(clean, retain_scores=True)
    assert result.best.order == result.greedy.order == ("A", "B", "C")
    assert result.best.held_ids == ()
    assert len(result.scores) == result.orders_evaluated == 6
    assert solve(challenge).scores == ()


def test_rollback_trace_and_optimum_match_independent_reference(challenge):
    states = {frozenset(s.active): frozenset(s.unsafe_ids) for s in challenge.states}
    result = solve(challenge, direction="rollback", retain_scores=True)
    assert (result.best.order, result.best.held_ids) == reference_solve(
        challenge.components, states, direction="rollback")
    assert result.best.order == ("C", "A", "B")
    assert [step.version_set for step in result.best.steps] == [("A", "B"), ("B",), ()]
    assert result.best.held_ids == ("Q", "R")


def test_seeded_small_tables_agree_with_independent_recursive_oracle():
    generator = random.Random(30817)
    # 60 deterministic small tables, each checked in both directions.
    for count in range(1, 6):
        components = tuple(f"component-{i}" for i in range(count))
        requests = tuple(f"request-{i}" for i in range(7))
        for _ in range(12):
            states = []
            for mask in range(1 << count):
                active = tuple(c for i, c in enumerate(components) if mask & (1 << i))
                intermediate = 0 < mask < (1 << count) - 1
                unsafe = tuple(r for r in requests if generator.random() < 0.35) if intermediate else ()
                states.append(UnsafeState(active, unsafe))
            table = UnsafeTable(components, requests, tuple(states))
            mapping = {frozenset(s.active): frozenset(s.unsafe_ids) for s in table.states}
            for direction in ("forward", "rollback"):
                result = solve(table, direction=direction, retain_scores=True)
                expected = reference_solve(components, mapping, direction)
                assert (result.best.order, result.best.held_ids) == expected
                assert result.orders_evaluated == factorial(count)
                assert result.greedy.hold_count >= result.best.hold_count
                for route in result.scores:
                    assert route.held_ids == reference_score(components, mapping, route.order, direction)


def test_held_identity_is_preserved_when_paths_reach_same_state():
    components = ("A", "B", "C", "D")
    states = []
    exceptions = {(): (), components: (), ("A",): ("P",), ("B",): ("Q",),
                  ("A", "B"): (), ("A", "B", "C"): ("Q",)}
    for mask in range(16):
        active = tuple(c for i, c in enumerate(components) if mask & (1 << i))
        states.append(UnsafeState(active, exceptions.get(active, ("X", "Y", "Z"))))
    table = UnsafeTable(components, ("P", "Q", "X", "Y", "Z"), tuple(states))
    result = solve(table)
    assert result.best.order == ("B", "A", "C", "D")
    assert result.best.held_ids == ("Q",)
    assert score(("A", "B", "C", "D"), table).hold_count == 2


def test_one_component_and_no_requests_are_well_defined():
    table = UnsafeTable(("only",), (), (UnsafeState((), ()), UnsafeState(("only",), ())))
    result = solve(table, max_orders=1)
    assert result.orders_evaluated == 1
    assert result.best.order == ("only",)
    assert result.best.hold_count == 0


@pytest.mark.parametrize("endpoint", [(), ("A", "B", "C")])
def test_unsafe_endpoints_refuse_scoring_and_search(endpoint, challenge):
    table = replace(challenge, states=tuple(replace(s, unsafe_ids=("P",)) if s.active == endpoint else s
                                             for s in challenge.states))
    for operation in (lambda: solve(table), lambda: score(("A", "B", "C"), table)):
        with pytest.raises(UnsafeEndpoints) as failure:
            operation()
        assert failure.value.endpoints[0].active == endpoint
        assert failure.value.endpoints[0].unsafe_ids == ("P",)


def test_work_limit_applies_before_enumeration_even_when_all_routes_are_clean(challenge, monkeypatch):
    clean = replace(challenge, states=tuple(replace(s, unsafe_ids=()) for s in challenge.states))

    def forbidden(*args, **kwargs):
        pytest.fail("Permutations were allocated before checking the factorial bound")

    monkeypatch.setattr("approvaldiff.planner.permutations", forbidden)
    with pytest.raises(ValueError, match="6 orders required, limit 5"):
        solve(clean, max_orders=5)


@pytest.mark.parametrize("value", [True, False, 0, -1, 1.5, "6", None])
def test_invalid_search_limit_is_an_error(value, challenge):
    with pytest.raises(ValueError, match="max_orders"):
        solve(challenge, max_orders=value)


@pytest.mark.parametrize("order", [("A",), ("A", "A", "B"), ("A", "B", "D"), "ABC",
                                   ("A", "B", None)])
def test_invalid_order_never_scores(order, challenge):
    with pytest.raises(ValueError, match="each component exactly once"):
        score(order, challenge)


def test_input_and_results_are_immutable(challenge):
    before = repr(challenge)
    result = solve(challenge)
    assert repr(challenge) == before
    assert solve(challenge) == result
    with pytest.raises(FrozenInstanceError):
        result.best.held_ids = ()
    with pytest.raises(ValueError, match="Direction"):
        solve(challenge, direction="backwards")
