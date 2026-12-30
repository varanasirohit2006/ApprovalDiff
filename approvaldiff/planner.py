"""Exhaustive rollout scoring over complete, domain-independent unsafe-ID tables."""

from dataclasses import dataclass
from itertools import combinations, permutations
from math import factorial

from .models import require_positive_int, require_text


MAX_STATES = 4096
DEFAULT_MAX_ORDERS = 40_320


def _ids(values: tuple[str, ...], name: str) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise ValueError(f"{name} must be a tuple")
    for value in values:
        require_text(value, name)
    if len(set(values)) != len(values):
        raise ValueError(f"Duplicate {name}")
    return tuple(sorted(values))


@dataclass(frozen=True)
class UnsafeState:
    active: tuple[str, ...]
    unsafe_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "active", _ids(self.active, "active component"))
        object.__setattr__(self, "unsafe_ids", _ids(self.unsafe_ids, "unsafe request ID"))


@dataclass(frozen=True)
class UnsafeTable:
    components: tuple[str, ...]
    request_ids: tuple[str, ...]
    states: tuple[UnsafeState, ...]

    def __post_init__(self) -> None:
        components = _ids(self.components, "component")
        request_ids = _ids(self.request_ids, "request ID")
        if not components:
            raise ValueError("At least one component is required")
        # Bound the exponential state space before enumerating expected keys.
        if len(components) > MAX_STATES.bit_length() - 1:
            raise ValueError(f"State limit exceeded: at most {MAX_STATES} states are supported")
        if not isinstance(self.states, tuple) or any(not isinstance(s, UnsafeState) for s in self.states):
            raise ValueError("states must be a tuple of UnsafeState records")
        known = set(components)
        requests = set(request_ids)
        seen = set()
        for state in self.states:
            if not set(state.active) <= known:
                raise ValueError(f"Unknown component in state: {state.active}")
            if state.active in seen:
                raise ValueError(f"Duplicate state: {state.active}")
            seen.add(state.active)
            if not set(state.unsafe_ids) <= requests:
                raise ValueError(f"Unknown request ID in state: {state.active}")
        expected = {state for size in range(len(components) + 1)
                    for state in combinations(components, size)}
        if seen != expected:
            raise ValueError(f"Missing states: {sorted(expected - seen)}")
        object.__setattr__(self, "components", components)
        object.__setattr__(self, "request_ids", request_ids)
        ordered_states = tuple(sorted(self.states, key=lambda s: (len(s.active), s.active)))
        object.__setattr__(self, "states", ordered_states)


class UnsafeEndpoints(ValueError):
    def __init__(self, endpoints: tuple[UnsafeState, ...]):
        self.endpoints = endpoints
        details = "; ".join(f"{state.active or 'baseline'}: {', '.join(state.unsafe_ids)}"
                            for state in endpoints)
        super().__init__(f"Unsafe baseline or final state; no plan is available ({details})")


@dataclass(frozen=True)
class PlanStep:
    component: str
    version_set: tuple[str, ...]
    affected_ids: tuple[str, ...]
    newly_held_ids: tuple[str, ...]


@dataclass(frozen=True)
class ScoredOrder:
    order: tuple[str, ...]
    direction: str
    steps: tuple[PlanStep, ...]
    held_ids: tuple[str, ...]

    @property
    def hold_count(self) -> int:
        return len(self.held_ids)


@dataclass(frozen=True)
class Solution:
    best: ScoredOrder
    greedy: ScoredOrder
    orders_evaluated: int
    total_orders: int
    scores: tuple[ScoredOrder, ...] = ()


def _prepare(unsafe: UnsafeTable, direction: str) -> dict[tuple[str, ...], frozenset[str]]:
    if not isinstance(unsafe, UnsafeTable):
        raise ValueError("Planning requires a complete UnsafeTable")
    if direction not in ("forward", "rollback"):
        raise ValueError("Direction must be forward or rollback")
    endpoints = tuple(state for state in (unsafe.states[0], unsafe.states[-1]) if state.unsafe_ids)
    if endpoints:
        raise UnsafeEndpoints(endpoints)
    return {state.active: frozenset(state.unsafe_ids) for state in unsafe.states}


def _score(order: tuple[str, ...], states: dict, direction: str) -> ScoredOrder:
    active = set() if direction == "forward" else set(order)
    held = set()
    steps = []
    for component in order:
        if direction == "forward":
            active.add(component)
        else:
            active.remove(component)
        key = tuple(sorted(active))
        affected = states[key]
        steps.append(PlanStep(component, key, tuple(sorted(affected)), tuple(sorted(affected - held))))
        held.update(affected)
    return ScoredOrder(order, direction, tuple(steps), tuple(sorted(held)))


def score(order: tuple[str, ...], unsafe: UnsafeTable, *, direction: str = "forward") -> ScoredOrder:
    states = _prepare(unsafe, direction)
    if (not isinstance(order, tuple) or any(not isinstance(c, str) for c in order)
            or len(order) != len(unsafe.components) or set(order) != set(unsafe.components)):
        raise ValueError("Order must contain each component exactly once")
    return _score(order, states, direction)


def _greedy(components: tuple[str, ...], states: dict, direction: str) -> ScoredOrder:
    active = set() if direction == "forward" else set(components)
    held = set()
    remaining = set(components)
    order = []
    while remaining:
        def next_key(component):
            next_active = active | {component} if direction == "forward" else active - {component}
            return len(states[tuple(sorted(next_active))] - held), component

        component = min(remaining, key=next_key)
        active = active | {component} if direction == "forward" else active - {component}
        held.update(states[tuple(sorted(active))])
        order.append(component)
        remaining.remove(component)
    return _score(tuple(order), states, direction)


def solve(unsafe: UnsafeTable, *, direction: str = "forward",
          max_orders: int = DEFAULT_MAX_ORDERS, retain_scores: bool = False) -> Solution:
    states = _prepare(unsafe, direction)
    require_positive_int(max_orders, "max_orders")
    if type(retain_scores) is not bool:
        raise ValueError("retain_scores must be a boolean")
    total = factorial(len(unsafe.components))
    if total > max_orders:
        raise ValueError(f"Exhaustive search limit exceeded: {total} orders required, limit {max_orders}")
    best = None
    retained = []
    evaluated = 0
    # Visit every order, even after finding cost zero. The count proves a completed exhaustive run.
    for order in permutations(unsafe.components):
        candidate = _score(order, states, direction)
        evaluated += 1
        if retain_scores:
            retained.append(candidate)
        if best is None or candidate.hold_count < best.hold_count:
            best = candidate
    # Rebuild the winning trace from the original table before returning a proven answer.
    checked = score(best.order, unsafe, direction=direction)
    if checked != best or evaluated != total:
        raise ValueError("Exhaustive search verification failed")
    return Solution(checked, _greedy(unsafe.components, states, direction), evaluated, total, tuple(retained))
