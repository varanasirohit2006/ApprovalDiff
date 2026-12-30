import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]


def run_plan(*arguments):
    return subprocess.run([sys.executable, "-m", "approvaldiff", "plan", *arguments],
                          cwd=ROOT, capture_output=True, text=True, timeout=15)


def test_full_challenge_command_returns_all_scores_and_blocked_optimum(tmp_path, challenge_expected):
    output = tmp_path / "challenge-report.json"
    completed = run_plan("--input", "fixtures/challenge.json", "--all-orders", "--gate",
                         "--json", "--run-id", "challenge-cli-test", "--output", str(output))
    assert completed.returncode == 1, completed.stderr
    report = json.loads(completed.stdout)
    assert json.loads(output.read_text(encoding="utf-8")) == report
    assert report["run_id"] == "challenge-cli-test"
    assert report["table_id"] == challenge_expected["table_id"]
    assert report["validation"]["states_received"] == report["validation"]["states_expected"] == 8
    assert report["optimization"]["orders_evaluated"] == report["optimization"]["total_orders"] == 6
    assert report["recommended_route"]["order"] == ["B", "A", "C"]
    assert report["recommended_route"]["held_ids"] == ["Q", "R"]
    assert [{key: route[key] for key in ("order", "held_ids", "hold_count")}
            for route in report["all_order_scores"]] == challenge_expected["scores"]
    assert report["optimization"]["greedy_route"]["hold_count"] == 3
    assert report["gate"]["exit_code"] == 1
    assert not list(tmp_path.glob(".approvaldiff-*.tmp"))


def test_inspection_mode_displays_scores_and_completes_without_releasing():
    completed = run_plan("--input", "fixtures/challenge.json", "--all-orders")
    assert completed.returncode == 0
    assert "B,A,C: 2 holds (Q, R)" in completed.stdout
    assert "Automatic release: BLOCK" in completed.stdout
    assert "6/6 orders" in completed.stdout
    assert "saved: 1" in completed.stdout


def test_requested_order_is_preserved_alongside_the_recommendation():
    completed = run_plan("--input", "fixtures/challenge.json", "--order", "A,B,C", "--gate", "--json")
    assert completed.returncode == 1
    report = json.loads(completed.stdout)
    assert report["chosen_route"]["order"] == ["A", "B", "C"]
    assert report["chosen_route"]["hold_count"] == 3
    assert report["recommended_route"]["order"] == ["B", "A", "C"]
    assert report["order_source"] == "requested"
    assert report["all_order_scores"] == []


def test_rollback_table_command_uses_component_removal_order():
    completed = run_plan("--input", "fixtures/challenge.json", "--direction", "rollback", "--json")
    assert completed.returncode == 0
    report = json.loads(completed.stdout)
    assert report["recommended_route"]["order"] == ["C", "A", "B"]
    assert report["recommended_route"]["steps"][-1]["version_set"] == []
    assert report["gate"]["decision"] == "block"


@pytest.mark.parametrize("extra,reason", [
    (("--order", "A,A,B"), "each component exactly once"),
    (("--order", "A,B,Z"), "each component exactly once"),
    (("--max-orders", "5"), "6 orders required, limit 5"),
    (("--max-orders", "0"), "positive integer"),
])
def test_invalid_planning_request_returns_error_and_no_optimum(extra, reason):
    completed = run_plan("--input", "fixtures/challenge.json", "--json", "--solver", "exhaustive", *extra)
    assert completed.returncode == 2
    assert "Traceback" not in completed.stderr
    report = json.loads(completed.stdout)
    assert report["gate"]["exit_code"] == 2
    assert reason in report["gate"]["reason"]
    assert report["optimization"] is report["chosen_route"] is report["recommended_route"] is None


@pytest.mark.parametrize("change,exit_code,reason", [
    ("off_path_missing", 2, "Missing states"),
    ("baseline_unsafe", 1, "Unsafe baseline"),
    ("final_unsafe", 1, "Unsafe baseline"),
    ("all_clean", 1, "no verified replay evidence"),
])
def test_incomplete_unsafe_or_unverified_tables_never_pass(
        change, exit_code, reason, tmp_path, challenge_path):
    data = json.loads(challenge_path.read_text(encoding="utf-8"))
    if change == "off_path_missing":
        data["states"] = [s for s in data["states"] if s["active"] != ["A", "C"]]
    elif change == "baseline_unsafe":
        data["states"][0]["unsafe_ids"] = ["P"]
    elif change == "final_unsafe":
        data["states"][-1]["unsafe_ids"] = ["Q"]
    else:
        for state in data["states"]:
            state["unsafe_ids"] = []
    path = tmp_path / "input.json"
    output = tmp_path / "result.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    completed = run_plan("--input", str(path), "--gate", "--json", "--output", str(output))
    assert completed.returncode == exit_code
    report = json.loads(completed.stdout)
    assert reason in report["gate"]["reason"]
    assert report == json.loads(output.read_text(encoding="utf-8"))
    if change != "all_clean":
        assert report["recommended_route"] is report["optimization"] is None
    if change in ("baseline_unsafe", "final_unsafe"):
        assert report["endpoint_findings"][0]["unsafe_ids"]


def test_missing_input_file_is_an_error_without_traceback():
    completed = run_plan("--input", "no-such-plan.json", "--json", "--gate")
    assert completed.returncode == 2
    assert json.loads(completed.stdout)["gate"]["decision"] == "error"
    assert "Traceback" not in completed.stderr


def test_plan_output_cannot_replace_the_input_file(tmp_path, challenge_path):
    path = tmp_path / "input.json"
    path.write_bytes(challenge_path.read_bytes())
    before = path.read_bytes()
    completed = run_plan("--input", str(path), "--output", str(path), "--json", "--gate")
    assert completed.returncode == 2
    assert path.read_bytes() == before
    assert "must not overwrite" in json.loads(completed.stdout)["gate"]["reason"]


@pytest.mark.parametrize("command", ["plan", "scan"])
@pytest.mark.parametrize("target", ["fixtures/challenge.json", "fixtures/expected/planning/challenge.json"])
def test_neither_command_can_overwrite_any_repository_fixture(command, target):
    path = ROOT / target
    before = path.read_bytes()
    arguments = ["--input", "fixtures/challenge.json"] if command == "plan" else ["--candidate", "fixed"]
    completed = subprocess.run([sys.executable, "-m", "approvaldiff", command, *arguments,
                                "--output", str(path), "--json", "--gate"],
                               cwd=ROOT, capture_output=True, text=True, timeout=15)
    assert completed.returncode == 2
    assert json.loads(completed.stdout)["gate"]["decision"] == "error"
    assert path.read_bytes() == before


def test_plan_saves_report_by_default(tmp_path, monkeypatch, capsys):
    from approvaldiff.cli import main
    monkeypatch.setattr("approvaldiff.cli.DEFAULT_REPORT_DIRECTORY", tmp_path)
    assert main(["plan", "--input", "fixtures/challenge.json", "--gate", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    files = list(tmp_path.glob("plan-*.json"))
    assert len(files) == 1
    assert json.loads(files[0].read_text(encoding="utf-8")) == report


def test_plan_report_write_failure_returns_error(tmp_path):
    completed = run_plan("--input", "fixtures/challenge.json", "--output", str(tmp_path), "--json")
    assert completed.returncode == 2
    report = json.loads(completed.stdout)
    assert "could not be written" in report["gate"]["reason"]
    assert report["recommended_route"] is report["optimization"] is None


def test_scan_search_limit_blocks_without_partial_optimum():
    completed = subprocess.run([sys.executable, "-m", "approvaldiff", "scan", "--candidate", "fixed",
                                "--max-orders", "1", "--solver", "exhaustive", "--json", "--gate"],
                               cwd=ROOT, capture_output=True, text=True, timeout=15)
    assert completed.returncode == 2
    report = json.loads(completed.stdout)
    assert report["coverage"]["complete"] is True
    assert report["optimization"] is report["chosen_route"] is report["recommended_route"] is None
