from dataclasses import replace
import json
import socket

import pytest

from approvaldiff.fixtures import load_plan_input
from approvaldiff.planner import solve
from approvaldiff.release import assess
from approvaldiff.replay import build_manifest, execute, scan, verify
from approvaldiff.report import build_plan_report, build_report


def test_challenge_recommendation_does_not_change_selected_order_gate(challenge):
    solution = solve(challenge, retain_scores=True)
    report = build_plan_report("challenge", challenge, solution, run_id="planning-test",
                               requested_order=("A", "B", "C"))
    assert report["chosen_route"]["held_ids"] == ("P", "Q", "R")
    assert report["recommended_route"]["held_ids"] == ("Q", "R")
    assert report["optimization"]["holds_saved_vs_greedy"] == 1
    assert report["gate"]["decision"] == "block"
    assert report["gate"]["exit_code"] == 1
    assert report["release_evidence_verified"] is False
    assert report["order_source"] == "requested"


def test_zero_hold_puzzle_still_cannot_authorize_a_release(challenge):
    table = replace(challenge, states=tuple(replace(s, unsafe_ids=()) for s in challenge.states))
    solution = solve(table)
    report = build_plan_report("clean-puzzle", table, solution, run_id="clean-puzzle-test")
    assert report["optimization"]["minimum_hold_count"] == 0
    assert report["optimization"]["optimal"] is True
    assert report["gate"]["exit_code"] == 1
    assert "no verified replay evidence" in report["gate"]["reason"]


def test_scan_reports_exact_result_but_keeps_selected_order_blocked(replay_run, carriers):
    run = replace(replay_run, carriers=carriers)
    verified = scan(run)
    assessment = assess(verified, ("B", "C", "A"))
    report = build_report(run, verified, assessment, requested_order=("B", "C", "A"))
    assert report["gate"]["exit_code"] == 1
    assert report["chosen_route"]["hold_count"] == 3
    assert report["recommended_route"]["hold_count"] == 0
    assert report["recommended_route"]["order"] == ("A", "B", "C")
    assert report["optimization"]["method"] == "exact"
    assert report["optimization"]["orders_evaluated"] == 0
    assert report["optimization"]["total_orders"] == 6
    assert report["optimization"]["search_stats"]["states_processed"] == 8
    assert report["optimization"]["minimum_hold_count"] == 0
    assert all("findings" in step for step in report["chosen_route"]["steps"])


def test_incomplete_evidence_never_reaches_planner(replay_run, monkeypatch):
    rows = execute(replay_run, build_manifest(replay_run))
    verified = verify(replay_run, rows[:-1])

    def forbidden(*args, **kwargs):
        pytest.fail("Incomplete evidence reached planner")

    monkeypatch.setattr("approvaldiff.release.search", forbidden)
    assessment = assess(verified)
    assert assessment.exit_code == 2
    assert assessment.chosen_route is assessment.recommended_route is assessment.optimization is None


def test_search_limit_in_verified_scan_returns_no_partial_recommendation(replay_run):
    verified = scan(replay_run)
    assessment = assess(verified, max_orders=1, solver="exhaustive")
    report = build_report(replay_run, verified, assessment)
    assert report["coverage"]["complete"] is True
    assert report["gate"]["exit_code"] == 2
    assert report["optimization"] is report["chosen_route"] is report["recommended_route"] is None
    assert "2 orders required, limit 1" in report["gate"]["reason"]


def test_planning_is_offline_and_does_not_modify_input(challenge_path, monkeypatch):
    before = challenge_path.read_bytes()

    def forbidden(*args, **kwargs):
        pytest.fail("Planner attempted network access")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    table_id, table = load_plan_input(challenge_path)
    solution = solve(table, retain_scores=True)
    report = build_plan_report(table_id, table, solution, run_id="offline-test")
    assert json.loads(json.dumps(report))["recommended_route"]["held_ids"] == ["Q", "R"]
    assert challenge_path.read_bytes() == before
