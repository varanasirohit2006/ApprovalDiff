from pathlib import Path

import pytest

from approvaldiff.fixtures import load_catalog, load_snapshot


@pytest.fixture
def fixture_dir():
    return Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture
def snapshot(fixture_dir):
    return load_snapshot(fixture_dir / "shipping_approvals.json")


@pytest.fixture
def catalogs(fixture_dir):
    return {version: load_catalog(fixture_dir / f"catalog_{version}.json")
            for version in ("old", "new")}


@pytest.fixture
def filter_proposal(snapshot):
    return next(p for p in snapshot.proposals if p.tool_arguments.sku == "F-12")
