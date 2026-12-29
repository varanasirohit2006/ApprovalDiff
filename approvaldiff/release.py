"""Assess a selected rollout against complete evidence and find a zero-hold route."""

from dataclasses import dataclass

from .replay import Finding, VerifiedScan


@dataclass(frozen=True)
class RouteStep:
    component: str
    version_set: tuple[str, ...]
    affected_ids: tuple[str, ...]
    newly_held_ids: tuple[str, ...]
    findings: tuple[Finding, ...]


@dataclass(frozen=True)
class Route:
    order: tuple[str, ...]
    direction: str
    steps: tuple[RouteStep, ...]
    held_ids: tuple[str, ...]

    @property
    def hold_count(self) -> int:
        return len(self.held_ids)


@dataclass(frozen=True)
class Assessment:
    decision: str
    reason: str
    chosen_route: Route | None = None
    recommended_route: Route | None = None

    @property
    def exit_code(self) -> int:
        return {"pass": 0, "block": 1, "error": 2}[self.decision]


def validate_order(order: tuple[str, ...], components: tuple[str, ...]) -> None:
    if (not isinstance(order, tuple) or len(order) != len(components)
            or any(not isinstance(component, str) for component in order)
            or set(order) != set(components)):
        raise ValueError("Order must contain each component exactly once")


def _route(scan_result: VerifiedScan, order: tuple[str, ...], direction: str) -> Route:
    active = set() if direction == "forward" else set(scan_result.manifest.components)
    held = set()
    steps = []
    for component in order:
        if direction == "forward":
            active.add(component)
        else:
            active.remove(component)
        state = scan_result.state(tuple(active))
        affected = set(state.unsafe_ids)
        steps.append(RouteStep(component, state.version_set, state.unsafe_ids,
                               tuple(sorted(affected - held)), state.findings))
        held |= affected
    return Route(order, direction, tuple(steps), tuple(sorted(held)))


def _zero_hold_order(scan_result: VerifiedScan, direction: str) -> tuple[str, ...] | None:
    # Reachability through safe states only. Minimizing positive hold costs is Phase 3-4 work.
    components = frozenset(scan_result.manifest.components)
    start, goal = (frozenset(), components) if direction == "forward" else (components, frozenset())
    dead_ends = set()

    def visit(active: frozenset[str]) -> tuple[str, ...] | None:
        if active == goal:
            return ()
        if active in dead_ends:
            return None
        available = components - active if direction == "forward" else active
        for component in sorted(available):
            next_active = active | {component} if direction == "forward" else active - {component}
            if scan_result.state(tuple(next_active)).unsafe_ids:
                continue
            suffix = visit(next_active)
            if suffix is not None:
                return (component,) + suffix
        dead_ends.add(active)
        return None

    return visit(start)


def assess(scan_result: VerifiedScan, order: tuple[str, ...] | None = None, *,
           direction: str = "forward") -> Assessment:
    if direction not in ("forward", "rollback"):
        raise ValueError("Direction must be forward or rollback")
    if order is not None:
        validate_order(order, scan_result.manifest.components)
    if not scan_result.complete:
        return Assessment("error", "Incomplete or invalid replay evidence; no rollout is available")
    if not scan_result.endpoints_safe:
        return Assessment("block", "Unsafe baseline or final state; no rollout is available")
    safe_order = _zero_hold_order(scan_result, direction)
    recommendation = _route(scan_result, safe_order, direction) if safe_order is not None else None
    selected_order = order if order is not None else (safe_order or scan_result.manifest.components)
    selected = _route(scan_result, selected_order, direction)
    if selected.held_ids:
        return Assessment("block", "The selected order requires holds and cannot pass automatically",
                          selected, recommendation)
    return Assessment("pass", "Complete evidence and zero holds for the selected simulated order",
                      selected, recommendation)
