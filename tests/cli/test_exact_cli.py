import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "approvaldiff", *args], cwd=ROOT,
                          capture_output=True, text=True, timeout=15)


def test_exact_is_default_and_handles_history_trap():
    completed = run_cli("plan", "--input", "fixtures/planning/history-trap.json", "--json", "--gate")
    assert completed.returncode == 1, completed.stderr
    report = json.loads(completed.stdout)
    assert report["recommended_route"]["order"] == ["B", "A", "C", "D"]
    assert report["recommended_route"]["held_ids"] == ["Q"]
    assert report["optimization"]["method"] == "exact"
    assert report["optimization"]["orders_evaluated"] == 0
    assert report["optimization"]["search_stats"]["state_count"] == 16


@pytest.mark.parametrize("limit", ["--max-transitions", "--max-labels", "--max-comparisons"])
def test_mid_search_limit_returns_incomplete_error_report(limit, tmp_path):
    destination = tmp_path / "incomplete.json"
    completed = run_cli("plan", "--input", "fixtures/challenge.json", limit, "1",
                         "--gate", "--json", "--output", str(destination))
    assert completed.returncode == 2
    report = json.loads(completed.stdout)
    assert report == json.loads(destination.read_text(encoding="utf-8"))
    assert report["chosen_route"] is report["recommended_route"] is report["optimization"] is None
    assert report["search_failure"]["optimal"] is report["search_failure"]["complete"] is False
    assert "incomplete" in report["gate"]["reason"]


def test_exhaustive_remains_selectable_and_all_order_audit_is_bounded():
    completed = run_cli("plan", "--input", "fixtures/challenge.json", "--solver", "exhaustive", "--json")
    report = json.loads(completed.stdout)
    assert completed.returncode == 0
    assert report["optimization"]["method"] == "exhaustive"
    assert report["optimization"]["orders_evaluated"] == 6
    failed = run_cli("plan", "--input", "fixtures/challenge.json", "--max-orders", "5",
                     "--all-orders", "--json")
    assert failed.returncode == 2
    assert json.loads(failed.stdout)["recommended_route"] is None


def test_exact_scan_has_no_optimum_after_resource_stop():
    completed = run_cli("scan", "--candidate", "fixed", "--max-transitions", "1", "--json", "--gate")
    assert completed.returncode == 2
    report = json.loads(completed.stdout)
    assert report["coverage"]["complete"]
    assert report["optimization"] is report["recommended_route"] is None
    assert not report["search_failure"]["complete"]
