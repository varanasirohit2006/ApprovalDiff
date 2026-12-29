import json
from pathlib import Path

import pytest

from approvaldiff.report import write_report


def test_atomic_report_replace_leaves_no_temporary_files(tmp_path):
    destination = tmp_path / "result.json"
    destination.write_text('{"old": true}', encoding="utf-8")
    write_report(destination, {"run_id": "new-run", "gate": {"decision": "block"}})
    assert json.loads(destination.read_text(encoding="utf-8"))["run_id"] == "new-run"
    assert not list(tmp_path.glob(".approvaldiff-*.tmp"))


def test_failed_replace_preserves_previous_report_and_cleans_temporary_file(tmp_path, monkeypatch):
    destination = tmp_path / "result.json"
    original = '{"run_id": "previous-run"}'
    destination.write_text(original, encoding="utf-8")

    def cannot_replace(*args, **kwargs):
        raise OSError("Simulated filesystem failure")

    monkeypatch.setattr(Path, "replace", cannot_replace)
    with pytest.raises(OSError, match="filesystem failure"):
        write_report(destination, {"run_id": "new-run"})
    assert destination.read_text(encoding="utf-8") == original
    assert not list(tmp_path.glob(".approvaldiff-*.tmp"))
