"""Load explicit, versioned JSON inputs without normalizing saved calls."""

import json
from pathlib import Path

from .models import (CarrierRules, CarrierVersion, Catalog, CatalogItem, CatalogVersion,
                     Promise, Proposal, Snapshot, ToolArguments, Unit, require_schema, require_text)
from .planner import UnsafeState, UnsafeTable


DEFAULT_SHIPPING_DIRECTORY = Path(__file__).resolve().parent.parent / "fixtures" / "shipping"


def _unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"),
                      object_pairs_hook=_unique_object)


def _fields(value: object, required: set[str], optional: set[str] = frozenset()) -> dict:
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    missing = required - value.keys()
    extra = value.keys() - required - optional
    if missing or extra:
        raise ValueError(f"Invalid fields: missing={sorted(missing)}, extra={sorted(extra)}")
    return value


def _array(value: object, field: str) -> list:
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a JSON array")
    return value


def load_snapshot(path: Path) -> Snapshot:
    data = _fields(_read(path), {"schema_version", "snapshot_id", "proposals"})
    proposals = []
    for entry in _array(data["proposals"], "proposals"):
        row = _fields(entry, {"approval_id", "checkpoint_id", "workflow_type",
                              "tool_arguments", "promise"})
        raw = dict(_fields(row["tool_arguments"],
                           {"order", "sku", "qty", "destination"}, {"unit"}))
        if "unit" in raw:
            raw["unit"] = Unit(raw["unit"])
        promise = _fields(row["promise"], {"schema_version", "action_type",
                                            "order", "sku", "destination", "pieces"})
        proposals.append(Proposal(
            approval_id=row["approval_id"], checkpoint_id=row["checkpoint_id"],
            workflow_type=row["workflow_type"], tool_arguments=ToolArguments(**raw),
            promise=Promise(**promise)))
    return Snapshot(data["schema_version"], data["snapshot_id"], tuple(proposals))


def load_catalog(path: Path) -> Catalog:
    data = _fields(_read(path), {"schema_version", "version", "items"})
    items = []
    for entry in _array(data["items"], "items"):
        row = _fields(entry, {"sku", "case_size", "default_unit",
                              "fast_shipping", "available_units"})
        items.append(CatalogItem(
            sku=row["sku"], case_size=row["case_size"],
            default_unit=Unit(row["default_unit"]), fast_shipping=row["fast_shipping"],
            available_units=tuple(Unit(unit) for unit in
                                  _array(row["available_units"], "available_units"))))
    return Catalog(data["schema_version"], CatalogVersion(data["version"]), tuple(items))


def load_carrier(path: Path) -> CarrierRules:
    data = _fields(_read(path), {"schema_version", "version", "missing_unit_case_skus"})
    return CarrierRules(data["schema_version"], CarrierVersion(data["version"]),
                        tuple(_array(data["missing_unit_case_skus"], "missing_unit_case_skus")))


def load_plan_input(path: Path) -> tuple[str, UnsafeTable]:
    data = _fields(_read(path), {"schema_version", "table_id", "components", "request_ids", "states"})
    require_schema(data["schema_version"])
    require_text(data["table_id"], "table_id")
    states = []
    for value in _array(data["states"], "states"):
        row = _fields(value, {"active", "unsafe_ids"})
        states.append(UnsafeState(tuple(_array(row["active"], "active")),
                                  tuple(_array(row["unsafe_ids"], "unsafe_ids"))))
    table = UnsafeTable(tuple(_array(data["components"], "components")),
                        tuple(_array(data["request_ids"], "request_ids")), tuple(states))
    return data["table_id"], table
