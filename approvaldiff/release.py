"""Assess a selected rollout and recommend the minimum distinct holds from verified evidence."""

from dataclasses import dataclass

from .planner import (DEFAULT_MAX_COMPARISONS, DEFAULT_MAX_LABELS, DEFAULT_MAX_ORDERS,
                      DEFAULT_MAX_TRANSITIONS, SearchLimit, SearchStats, Solution,
                      UnsafeState, UnsafeTable, search)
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
    optimization: Solution | None = None
    search_failure: SearchStats | None = None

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


def assess(scan_result: VerifiedScan, order: tuple[str, ...] | None = None, *,
           direction: str = "forward", max_orders: int = DEFAULT_MAX_ORDERS, solver: str = "exact",
           max_transitions: int = DEFAULT_MAX_TRANSITIONS, max_labels: int = DEFAULT_MAX_LABELS,
           max_comparisons: int = DEFAULT_MAX_COMPARISONS) -> Assessment:
    if direction not in ("forward", "rollback"):
        raise ValueError("Direction must be forward or rollback")
    if order is not None:
        validate_order(order, scan_result.manifest.components)
    if not scan_result.complete:
        return Assessment("error", "Incomplete or invalid replay evidence; no rollout is available")
    if not scan_result.endpoints_safe:
        return Assessment("block", "Unsafe baseline or final state; no rollout is available")
    try:
        table = UnsafeTable(scan_result.manifest.components,
                            tuple(sorted({row.proposal.approval_id for row in scan_result.rows})),
                            tuple(UnsafeState(state.version_set, state.unsafe_ids)
                                  for state in scan_result.states))
        optimization = search(table, method=solver, direction=direction, max_orders=max_orders,
                              max_transitions=max_transitions, max_labels=max_labels,
                              max_comparisons=max_comparisons)
    except SearchLimit as failure:
        return Assessment("error", f"Planning did not complete: {failure}", search_failure=failure.stats)
    except ValueError as failure:
        return Assessment("error", f"Planning did not complete: {failure}")
    recommendation = _route(scan_result, optimization.best.order, direction)
    selected_order = order if order is not None else optimization.best.order
    selected = _route(scan_result, selected_order, direction)
    if selected.held_ids:
        return Assessment("block", "The selected order requires holds and cannot pass automatically",
                          selected, recommendation, optimization)
    return Assessment("pass", "Complete evidence and zero holds for the selected simulated order",
                      selected, recommendation, optimization)
