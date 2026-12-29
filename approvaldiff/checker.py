"""Compare one simulation with the saved review, without looking up data."""

from dataclasses import dataclass

from .models import Decision, Promise, Result


@dataclass(frozen=True)
class Difference:
    field: str
    expected: str | int
    observed: str | int


@dataclass(frozen=True)
class Comparison:
    status: str
    differences: tuple[Difference, ...] = ()
    reason: str | None = None


def compare(promise: Promise, decision: Decision, result: Result) -> Comparison:
    if not isinstance(decision, Decision):
        raise ValueError("decision must be approve or reject as a Decision")
    expected_count = 0 if decision is Decision.REJECT else 1
    if decision is Decision.APPROVE and result.hold_reason is not None:
        return Comparison("hold", reason=result.hold_reason)
    differences = []
    if len(result.effects) != expected_count:
        differences.append(Difference("action_count", expected_count, len(result.effects)))
    if decision is Decision.APPROVE:
        # Keep every action visible, including duplicates and wrong extra actions.
        for index, effect in enumerate(result.effects):
            for field in ("action_type", "order", "sku", "destination", "pieces"):
                expected, observed = getattr(promise, field), getattr(effect, field)
                if expected != observed:
                    differences.append(Difference(f"effects[{index}].{field}",
                                                  expected, observed))
    return Comparison("mismatch" if differences else "match", tuple(differences))
