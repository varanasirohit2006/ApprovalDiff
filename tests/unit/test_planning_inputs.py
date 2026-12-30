from dataclasses import replace
import json

import pytest

from approvaldiff.fixtures import load_plan_input
from approvaldiff.planner import UnsafeState, UnsafeTable


def test_complete_state_validation_includes_states_off_the_optimal_path(challenge):
    with pytest.raises(ValueError, match="Missing states"):
        replace(challenge, states=tuple(s for s in challenge.states if s.active != ("A", "C")))
    with pytest.raises(ValueError, match="Duplicate state"):
        replace(challenge, states=challenge.states + (UnsafeState(("B", "A"), ("Q", "R")),))
    with pytest.raises(ValueError, match="Unknown request ID"):
        replace(challenge, states=tuple(UnsafeState(s.active, ("unknown",)) if s.active == ("A", "C") else s
                                        for s in challenge.states))


@pytest.mark.parametrize("changes,reason", [
    ({"components": ()}, "At least one"),
    ({"components": ("A", "A", "B")}, "Duplicate component"),
    ({"components": ("A", "B")}, "Unknown component"),
    ({"request_ids": ("P", "P")}, "Duplicate request ID"),
    ({"states": []}, "tuple of UnsafeState"),
    ({"states": ({},)}, "tuple of UnsafeState"),
])
def test_invalid_tables_are_rejected(changes, reason, challenge):
    with pytest.raises(ValueError, match=reason):
        replace(challenge, **changes)


@pytest.mark.parametrize("active,ids", [(("A", "A"), ()), (("A",), ("P", "P")),
                                      ((None,), ()), ((" ",), ()), (("A",), (True,)),
                                      (["A"], ())])
def test_invalid_state_types_or_duplicates_are_rejected(active, ids):
    with pytest.raises(ValueError):
        UnsafeState(active, ids)


def test_state_limit_applies_before_subset_allocation(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Subsets were allocated before the state-space limit check")

    monkeypatch.setattr("approvaldiff.planner.combinations", forbidden)
    with pytest.raises(ValueError, match="State limit"):
        UnsafeTable(tuple(str(i) for i in range(13)), (), ())


@pytest.mark.parametrize("change", ["schema", "extra", "missing", "null_states", "unknown_id",
                                   "duplicate_state", "wrong_active_type", "unknown_component"])
def test_strict_planning_json_loader(change, tmp_path, challenge_path):
    data = json.loads(challenge_path.read_text(encoding="utf-8"))
    if change == "schema":
        data["schema_version"] = True
    elif change == "extra":
        data["unexpected"] = 1
    elif change == "missing":
        del data["states"]
    elif change == "null_states":
        data["states"] = None
    elif change == "unknown_id":
        data["states"][5]["unsafe_ids"] = ["unknown"]
    elif change == "duplicate_state":
        data["states"][5] = {"active": ["B", "A"], "unsafe_ids": ["Q", "R"]}
    elif change == "wrong_active_type":
        data["states"][5]["active"] = "AC"
    elif change == "unknown_component":
        data["states"][5]["active"] = ["Z"]
    path = tmp_path / "invalid-plan.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        load_plan_input(path)


def test_duplicate_json_key_is_not_silently_normalized(tmp_path):
    path = tmp_path / "duplicate.json"
    path.write_text('{"schema_version": 1, "schema_version": 1}', encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        load_plan_input(path)
