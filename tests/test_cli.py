import json
from pathlib import Path
import socket
import subprocess
import sys

import pytest

from approvaldiff.__main__ import build_demo
from approvaldiff.models import Adapter


ROOT = Path(__file__).resolve().parents[1]


def run_cli(*arguments):
    return subprocess.run([sys.executable, "-m", "approvaldiff", *arguments],
                          cwd=ROOT, capture_output=True, text=True, timeout=15)


@pytest.mark.parametrize("candidate,final_mismatches", [("broken", 4), ("fixed", 0)])
def test_demo_emits_complete_observations(candidate, final_mismatches):
    completed = run_cli("demo", "--candidate", candidate, "--json")
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["kind"] == "simulation_demo"
    assert report["summary"] == {
        "requests": 6, "approved_outcomes": 24, "rejected_outcomes": 24,
        "rejected_actions": 0, "final_mismatches": final_mismatches, "final_holds": 0}
    assert len(report["requests"]) == 6
    assert all(len(row["outcomes"]) == 4 for row in report["requests"])
    assert all("unit" not in row["tool_arguments"] for row in report["requests"])


def test_table_shows_unchanged_call_and_explains_exit_code():
    completed = run_cli("demo")
    assert completed.returncode == 0
    assert "F-12" in completed.stdout
    assert "Final mismatches: 4/6" in completed.stdout
    assert "unchanged for every state" in completed.stdout
    assert "not a release gate" in completed.stdout


@pytest.mark.parametrize("arguments", [
    ("demo", "--candidate", "unknown"),
    ("demo", "--fixtures", "does-not-exist"), ("scan",), ("demo", "--gate")])
def test_invalid_invocation_blocks_with_error(arguments):
    completed = run_cli(*arguments)
    assert completed.returncode == 2
    assert completed.stderr
    assert "Traceback" not in completed.stderr
    assert not completed.stdout


def test_demo_is_offline_and_does_not_modify_inputs(fixture_dir, monkeypatch):
    before = {p.name: p.read_bytes() for p in fixture_dir.glob("*.json")}

    def forbidden_network(*args, **kwargs):
        raise AssertionError("Network access attempted during offline demo")

    monkeypatch.setattr(socket, "socket", forbidden_network)
    monkeypatch.setattr(socket, "create_connection", forbidden_network)
    first = build_demo(fixture_dir, Adapter.BROKEN)
    assert build_demo(fixture_dir, Adapter.FIXED)["summary"]["final_mismatches"] == 0
    assert build_demo(fixture_dir, Adapter.BROKEN) == first
    assert {p.name: p.read_bytes() for p in fixture_dir.glob("*.json")} == before


def test_broken_report_matches_checked_in_example(fixture_dir):
    report = json.loads(run_cli("demo", "--json").stdout)
    expected = json.loads((fixture_dir / "expected/phase1-broken.json").read_text(encoding="utf-8"))
    assert report == expected
