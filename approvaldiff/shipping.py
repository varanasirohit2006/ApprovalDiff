"""Simulate unit resolution; no fulfillment client or external effects."""

from .models import Adapter, Decision, Effect, EffectRecorder, Proposal, Result, Unit, Versions


def simulate(proposal: Proposal, versions: Versions,
             decision: Decision = Decision.APPROVE, *,
             recorder: EffectRecorder | None = None) -> Result:
    if not isinstance(decision, Decision):
        raise ValueError("decision must be approve or reject as a Decision")
    if recorder is None:
        recorder = EffectRecorder()
    if not isinstance(recorder, EffectRecorder) or recorder.effects:
        raise ValueError("A simulation requires a fresh empty EffectRecorder")
    if decision is Decision.REJECT:
        return Result()

    raw = proposal.tool_arguments
    item = versions.catalog.lookup(raw.sku)
    if item is None:
        return Result(hold_reason=f"Missing SKU: {raw.sku}")

    quantity = raw.qty
    if versions.adapter is Adapter.FIXED:
        # The reviewed promise expresses quantity in individual pieces.
        unit = Unit.PIECE
        quantity = proposal.promise.pieces
    elif raw.unit is not None:
        unit = raw.unit
    elif versions.adapter is Adapter.BROKEN and item.fast_shipping:
        unit = Unit.CASE
    elif versions.carrier is not None and raw.sku in versions.carrier.missing_unit_case_skus:
        unit = Unit.CASE
    else:
        unit = item.default_unit

    if unit not in item.available_units:
        return Result(hold_reason=f"Unavailable unit {unit.value!r} for SKU: {raw.sku}")

    pieces = quantity * item.case_size if unit is Unit.CASE else quantity
    effect = Effect("create_replacement", raw.order, raw.sku, raw.destination, pieces, unit)
    recorder.append(effect)
    return Result(effects=recorder.effects)
