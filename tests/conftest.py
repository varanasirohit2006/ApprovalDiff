from pathlib import Path

import pytest

from approvaldiff.fixtures import load_carrier, load_catalog, load_snapshot
from approvaldiff.models import Adapter
from approvaldiff.replay import ReplayRun


@pytest.fixture
def fixture_dir():
    return Path(__file__).resolve().parents[1] / "fixtures" / "shipping"


@pytest.fixture
def expected_dir():
    return Path(__file__).resolve().parents[1] / "fixtures" / "expected" / "shipping"


@pytest.fixture
def snapshot(fixture_dir):
    return load_snapshot(fixture_dir / "approvals.json")


@pytest.fixture
def catalogs(fixture_dir):
    return {version: load_catalog(fixture_dir / f"catalog_{version}.json")
            for version in ("old", "new")}


@pytest.fixture
def filter_proposal(snapshot):
    return next(p for p in snapshot.proposals if p.tool_arguments.sku == "F-12")


@pytest.fixture
def carriers(fixture_dir):
    return tuple(load_carrier(fixture_dir / f"carrier_{version}.json") for version in ("old", "new"))


@pytest.fixture
def replay_run(snapshot, catalogs):
    return ReplayRun(snapshot, Adapter.FIXED, (catalogs["old"], catalogs["new"]), run_id="test-run")
