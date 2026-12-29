import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]


def run_scan(*arguments):
    return subprocess.run([sys.executable, "-m", "approvaldiff", "scan", *arguments],
                          cwd=ROOT, capture_output=True, text=True, timeout=15)


@pytest.mark.parametrize("candidate,order,expected_code,holds", [
    ("broken", "A,B", 1, None), ("fixed", "B,A", 1, 2), ("fixed", "A,B", 0, 0)])
def test_scan_gate_reports_the_selected_order(candidate, order, expected_code, holds):
    completed = run_scan("--candidate", candidate, "--order", order, "--gate", "--json")
    assert completed.returncode == expected_code, completed.stderr
    report = json.loads(completed.stdout)
    assert report["kind"] == "replay_scan"
    assert report["coverage"] == {"expected": 48, "received": 48, "complete": True,
                                   "missing_keys": [], "extra_keys": [], "duplicate_keys": [], "issues": []}
    assert report["requested_order"] == order.split(",")
    assert report["gate"]["exit_code"] == expected_code
    assert len(report["replays"]) == 48
    assert all("unit" not in row["proposal"]["tool_arguments"] for row in report["replays"])
    if holds is None:
        assert report["chosen_route"] is report["recommended_route"] is None
        assert report["summary"]["final_mismatches"] == 4
    else:
        assert report["chosen_route"]["hold_count"] == holds
        assert report["chosen_route"]["order"] == order.split(",")
        assert report["recommended_route"]["order"] == ["A", "B"]


def test_carrier_scan_saves_all_evidence_under_generated_reports(tmp_path):
    destination = tmp_path / "reports" / "carrier.json"
    completed = run_scan("--candidate", "fixed", "--with-carrier", "--order", "A,C,B",
                         "--gate", "--json", "--run-id", "carrier-cli-test", "--output", str(destination))
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report == json.loads(destination.read_text(encoding="utf-8"))
    assert report["run_id"] == "carrier-cli-test"
    assert report["coverage"]["expected"] == report["coverage"]["received"] == 96
    assert report["components"] == ["A", "B", "C"]
    assert len(report["replays"]) == 96
    assert not list(destination.parent.glob(".approvaldiff-*.tmp"))


def test_ungated_inspection_does_not_change_gate_verdict():
    completed = run_scan("--candidate", "fixed", "--order", "B,A", "--json")
    assert completed.returncode == 0
    assert json.loads(completed.stdout)["gate"]["decision"] == "block"


def test_no_order_uses_a_labelled_zero_hold_recommendation():
    completed = run_scan("--candidate", "fixed", "--gate", "--json")
    report = json.loads(completed.stdout)
    assert completed.returncode == 0
    assert report["requested_order"] is None
    assert report["order_source"] == "zero_hold_recommendation"
    assert report["chosen_route"]["order"] == ["A", "B"]


@pytest.mark.parametrize("extra,reason", [
    (("--order", "A,A"), "each component exactly once"),
    (("--order", "A,Z"), "each component exactly once"),
    (("--max-replays", "47"), "Replay limit exceeded"),
    (("--max-replays", "0"), "positive integer"),
    (("--fixtures", "missing-shipping-inputs"), "approvals"),
])
def test_invalid_inputs_produce_error_report_and_exit_two(extra, reason):
    completed = run_scan("--candidate", "fixed", "--json", *extra)
    assert completed.returncode == 2
    assert "Traceback" not in completed.stderr
    report = json.loads(completed.stdout)
    assert report["coverage"]["complete"] is False
    assert report["gate"]["decision"] == "error"
    # A missing directory may fail on the first catalog before the approval file.
    if reason == "approvals":
        assert "missing-shipping-inputs" in report["gate"]["reason"]
    else:
        assert reason in report["gate"]["reason"]
    assert report["chosen_route"] is report["recommended_route"] is None


def test_invalid_order_is_rejected_before_any_replay(monkeypatch, capsys):
    from approvaldiff.cli import main

    def forbidden_scan(*args, **kwargs):
        pytest.fail("Invalid order reached replay execution")

    monkeypatch.setattr("approvaldiff.cli.scan", forbidden_scan)
    assert main(["scan", "--candidate", "fixed", "--order", "B,B", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["gate"]["decision"] == "error"


def test_failed_scan_can_still_save_an_error_report(tmp_path):
    destination = tmp_path / "failed.json"
    completed = run_scan("--candidate", "fixed", "--max-replays", "1",
                         "--gate", "--output", str(destination), "--json")
    assert completed.returncode == 2
    assert json.loads(destination.read_text(encoding="utf-8")) == json.loads(completed.stdout)


def test_output_cannot_overwrite_pinned_inputs(tmp_path, fixture_dir):
    inputs = tmp_path / "shipping"
    shutil.copytree(fixture_dir, inputs)
    destination = inputs / "catalog_new.json"
    before = destination.read_bytes()
    completed = run_scan("--candidate", "fixed", "--fixtures", str(inputs),
                         "--output", str(destination), "--json", "--gate")
    assert completed.returncode == 2
    assert "outside the shipping input directory" in json.loads(completed.stdout)["gate"]["reason"]
    assert destination.read_bytes() == before


def test_report_write_failure_blocks_even_a_clean_run(tmp_path):
    completed = run_scan("--candidate", "fixed", "--gate", "--json", "--output", str(tmp_path))
    assert completed.returncode == 2
    assert "could not be written" in json.loads(completed.stdout)["gate"]["reason"]


def test_rollback_cli_uses_removal_order():
    completed = run_scan("--candidate", "fixed", "--direction", "rollback",
                         "--order", "B,A", "--gate", "--json")
    assert completed.returncode == 0
    assert json.loads(completed.stdout)["chosen_route"]["steps"][-1]["version_set"] == []


def test_scan_saves_full_evidence_by_default(tmp_path, monkeypatch, capsys):
    from approvaldiff.cli import main
    monkeypatch.setattr("approvaldiff.cli.DEFAULT_REPORT_DIRECTORY", tmp_path)
    assert main(["scan", "--candidate", "fixed", "--gate", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    files = list(tmp_path.glob("scan-*.json"))
    assert len(files) == 1
    assert json.loads(files[0].read_text(encoding="utf-8")) == report
