from dataclasses import replace
import json

import pytest

from approvaldiff.fixtures import load_catalog, load_snapshot
from approvaldiff.models import Result, Versions


def test_saved_arguments_preserve_omitted_unit(fixture_dir, snapshot):
    saved = json.loads((fixture_dir / "shipping_approvals.json").read_text(encoding="utf-8"))
    assert [p.tool_arguments.as_dict() for p in snapshot.proposals] == [
        p["tool_arguments"] for p in saved["proposals"]]
    assert all("unit" not in p.tool_arguments.as_dict() for p in snapshot.proposals)


@pytest.mark.parametrize("invalid_quantity", [True, False, 0, -1, 1.5, "1", None])
def test_invalid_counts_fail_without_coercion(invalid_quantity, filter_proposal, catalogs):
    with pytest.raises(ValueError, match="qty"):
        replace(filter_proposal.tool_arguments, qty=invalid_quantity)
    with pytest.raises(ValueError, match="pieces"):
        replace(filter_proposal.promise, pieces=invalid_quantity)
    with pytest.raises(ValueError, match="case_size"):
        replace(catalogs["old"].items[0], case_size=invalid_quantity)


@pytest.mark.parametrize("field", ["approval_id", "checkpoint_id"])
def test_duplicate_identity_is_rejected(field, snapshot):
    duplicate = replace(snapshot.proposals[1], **{field: getattr(snapshot.proposals[0], field)})
    with pytest.raises(ValueError, match=f"Duplicate {field}"):
        replace(snapshot, proposals=(snapshot.proposals[0], duplicate))


@pytest.mark.parametrize("version", [True, 0, 2, "1", None])
def test_unknown_snapshot_and_promise_schemas_are_rejected(version, snapshot, filter_proposal):
    with pytest.raises(ValueError, match="schema_version"):
        replace(snapshot, schema_version=version)
    with pytest.raises(ValueError, match="schema_version"):
        replace(filter_proposal.promise, schema_version=version)


@pytest.mark.parametrize("text", [
    '{"schema_version": 1, "schema_version": 2}',
    '{"schema_version": 1, "snapshot_id": "x"}',
    '{"schema_version": 1, "snapshot_id": "x", "proposals": null}',
    '{"schema_version": 1, "snapshot_id": "x", "proposals": [], "unexpected": 1}',
    '[]', '{not json'])
def test_corrupt_or_ambiguous_json_is_an_error(text, tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        load_snapshot(path)


def test_catalog_identity_and_item_validation(catalogs):
    catalog = catalogs["old"]
    with pytest.raises(ValueError, match="Duplicate catalog SKU"):
        replace(catalog, items=(catalog.items[0], catalog.items[0]))
    with pytest.raises(ValueError, match="catalog version"):
        replace(catalog, version="future")
    with pytest.raises(ValueError, match="adapter version"):
        Versions("future", catalog)
    with pytest.raises(ValueError, match="boolean"):
        replace(catalog.items[0], fast_shipping="false")


def test_held_result_cannot_include_actions(filter_proposal, catalogs):
    from approvaldiff.models import Adapter
    from approvaldiff.shipping import simulate
    action = simulate(filter_proposal, Versions(Adapter.ORIGINAL, catalogs["old"]))
    with pytest.raises(ValueError, match="cannot emit"):
        Result(effects=action.effects, hold_reason="Missing SKU")


def test_catalog_loader_rejects_unknown_unit(tmp_path):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema_version": 1, "version": "old", "items": [{
        "sku": "X", "case_size": 12, "default_unit": "box",
        "fast_shipping": False, "available_units": ["piece"]}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="box"):
        load_catalog(path)
