"""Immutable shipping inputs and explicit evidence for one simulation."""

from dataclasses import dataclass
from enum import StrEnum


class Decision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class Adapter(StrEnum):
    ORIGINAL = "original"
    BROKEN = "broken"
    FIXED = "fixed"


class Unit(StrEnum):
    PIECE = "piece"
    CASE = "case"


class CatalogVersion(StrEnum):
    OLD = "old"
    NEW = "new"


class CarrierVersion(StrEnum):
    OLD = "old"
    NEW = "new"


def require_text(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")


def require_positive_int(value: int, field: str) -> None:
    # bool is an int subclass but is never a valid quantity.
    if type(value) is not int or value <= 0:
        raise ValueError(f"{field} must be a positive integer")


def require_schema(version: int) -> None:
    if type(version) is not int or version != 1:
        raise ValueError(f"Unsupported schema_version: {version!r}")


@dataclass(frozen=True)
class ToolArguments:
    order: str
    sku: str
    qty: int
    destination: str
    unit: Unit | None = None

    def __post_init__(self) -> None:
        for field in ("order", "sku", "destination"):
            require_text(getattr(self, field), field)
        require_positive_int(self.qty, "qty")
        if self.unit is not None and not isinstance(self.unit, Unit):
            raise ValueError("unit must be a Unit or omitted")

    def as_dict(self) -> dict:
        arguments = {"order": self.order, "sku": self.sku,
                     "qty": self.qty, "destination": self.destination}
        if self.unit is not None:
            arguments["unit"] = self.unit.value
        return arguments


@dataclass(frozen=True)
class Promise:
    schema_version: int
    action_type: str
    order: str
    sku: str
    destination: str
    pieces: int

    def __post_init__(self) -> None:
        require_schema(self.schema_version)
        if self.action_type != "create_replacement":
            raise ValueError("Shipping promise requires create_replacement")
        for field in ("order", "sku", "destination"):
            require_text(getattr(self, field), field)
        require_positive_int(self.pieces, "pieces")


@dataclass(frozen=True)
class Proposal:
    approval_id: str
    checkpoint_id: str
    workflow_type: str
    tool_arguments: ToolArguments
    promise: Promise

    def __post_init__(self) -> None:
        require_text(self.approval_id, "approval_id")
        require_text(self.checkpoint_id, "checkpoint_id")
        if self.workflow_type != "shipping":
            raise ValueError("Unsupported workflow_type")
        if not isinstance(self.tool_arguments, ToolArguments):
            raise ValueError("tool_arguments must be ToolArguments")
        if not isinstance(self.promise, Promise):
            raise ValueError("promise must be Promise")


@dataclass(frozen=True)
class Snapshot:
    schema_version: int
    snapshot_id: str
    proposals: tuple[Proposal, ...]

    def __post_init__(self) -> None:
        require_schema(self.schema_version)
        require_text(self.snapshot_id, "snapshot_id")
        if (not isinstance(self.proposals, tuple) or not self.proposals
                or any(not isinstance(p, Proposal) for p in self.proposals)):
            raise ValueError("proposals must be a nonempty tuple of Proposal records")
        for field in ("approval_id", "checkpoint_id"):
            ids = [getattr(p, field) for p in self.proposals]
            if len(ids) != len(set(ids)):
                raise ValueError(f"Duplicate {field}")


@dataclass(frozen=True)
class CatalogItem:
    sku: str
    case_size: int
    default_unit: Unit
    fast_shipping: bool
    available_units: tuple[Unit, ...]

    def __post_init__(self) -> None:
        require_text(self.sku, "sku")
        require_positive_int(self.case_size, "case_size")
        if not isinstance(self.default_unit, Unit):
            raise ValueError("default_unit must be a Unit")
        if type(self.fast_shipping) is not bool:
            raise ValueError("fast_shipping must be a boolean")
        if (not isinstance(self.available_units, tuple)
                or any(not isinstance(u, Unit) for u in self.available_units)
                or len(set(self.available_units)) != len(self.available_units)):
            raise ValueError("available_units must be a tuple of distinct Unit values")


@dataclass(frozen=True)
class Catalog:
    schema_version: int
    version: CatalogVersion
    items: tuple[CatalogItem, ...]

    def __post_init__(self) -> None:
        require_schema(self.schema_version)
        if not isinstance(self.version, CatalogVersion):
            raise ValueError("Unsupported catalog version")
        if (not isinstance(self.items, tuple)
                or any(not isinstance(item, CatalogItem) for item in self.items)):
            raise ValueError("items must be a tuple of CatalogItem records")
        if len({item.sku for item in self.items}) != len(self.items):
            raise ValueError("Duplicate catalog SKU")

    def lookup(self, sku: str) -> CatalogItem | None:
        return next((item for item in self.items if item.sku == sku), None)


@dataclass(frozen=True)
class CarrierRules:
    schema_version: int
    version: CarrierVersion
    missing_unit_case_skus: tuple[str, ...]

    def __post_init__(self) -> None:
        require_schema(self.schema_version)
        if not isinstance(self.version, CarrierVersion):
            raise ValueError("Unsupported carrier version")
        if not isinstance(self.missing_unit_case_skus, tuple):
            raise ValueError("missing_unit_case_skus must be a tuple")
        for sku in self.missing_unit_case_skus:
            require_text(sku, "carrier SKU")
        if len(set(self.missing_unit_case_skus)) != len(self.missing_unit_case_skus):
            raise ValueError("Duplicate carrier SKU")


@dataclass(frozen=True)
class Versions:
    adapter: Adapter
    catalog: Catalog
    carrier: CarrierRules | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.adapter, Adapter):
            raise ValueError("Unsupported adapter version")
        if not isinstance(self.catalog, Catalog):
            raise ValueError("catalog must be a Catalog")
        if self.carrier is not None and not isinstance(self.carrier, CarrierRules):
            raise ValueError("carrier must be CarrierRules or omitted")


@dataclass(frozen=True)
class Effect:
    action_type: str
    order: str
    sku: str
    destination: str
    pieces: int
    resolved_unit: Unit

    def __post_init__(self) -> None:
        for field in ("action_type", "order", "sku", "destination"):
            require_text(getattr(self, field), field)
        require_positive_int(self.pieces, "pieces")
        if not isinstance(self.resolved_unit, Unit):
            raise ValueError("resolved_unit must be a Unit")


class EffectRecorder:
    """A fresh append-only record of every attempted action in one replay."""

    def __init__(self) -> None:
        self._effects: list[Effect] = []

    def append(self, effect: Effect) -> None:
        if not isinstance(effect, Effect):
            raise ValueError("Only Effect records can be appended")
        self._effects.append(effect)

    @property
    def effects(self) -> tuple[Effect, ...]:
        return tuple(self._effects)


@dataclass(frozen=True)
class Result:
    effects: tuple[Effect, ...] = ()
    hold_reason: str | None = None

    def __post_init__(self) -> None:
        if (not isinstance(self.effects, tuple)
                or any(not isinstance(effect, Effect) for effect in self.effects)):
            raise ValueError("effects must be a tuple of Effect records")
        if self.hold_reason is not None:
            require_text(self.hold_reason, "hold_reason")
            if self.effects:
                raise ValueError("A held simulation cannot emit an action")
