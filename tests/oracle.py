"""Small, independent reference calculations for valid complete planning tables.

Keep this module free of application imports and production scoring helpers.
The recursive solver deliberately favors clarity over performance.
"""


def reference_score(
    components: tuple[str, ...],
    unsafe: dict[frozenset[str], frozenset[str]],
    order: tuple[str, ...],
    direction: str = "forward",
) -> tuple[str, ...]:
    """Return the distinct IDs exposed while following one complete order."""
    if direction not in ("forward", "rollback"):
        raise ValueError("Direction must be forward or rollback")
    if len(order) != len(components) or set(order) != set(components):
        raise ValueError("Order must contain each component exactly once")
    held = set()
    for step in range(1, len(order) + 1):
        changed = frozenset(order[:step])
        state = changed if direction == "forward" else frozenset(components) - changed
        for request_id in unsafe[state]:
            held.add(request_id)
    return tuple(sorted(held))


def reference_solve(
    components: tuple[str, ...],
    unsafe: dict[frozenset[str], frozenset[str]],
    direction: str = "forward",
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Enumerate every order recursively and keep the first cheapest order."""
    if direction not in ("forward", "rollback"):
        raise ValueError("Direction must be forward or rollback")
    best_order = None
    best_held = None

    def visit(prefix: tuple[str, ...], remaining: tuple[str, ...]) -> None:
        nonlocal best_order, best_held
        if not remaining:
            held = reference_score(components, unsafe, prefix, direction)
            if best_held is None or len(held) < len(best_held):
                best_order, best_held = prefix, held
            return
        for index, component in enumerate(remaining):
            visit(prefix + (component,), remaining[:index] + remaining[index + 1:])

    visit((), tuple(sorted(components)))
    return best_order, best_held
