import json
import subprocess
import sys

import pytest

from evaluation.journal import Journal, read, warmups

META = {
    "ids": ["S01", "S02"],
    "run_id": "test",
    "config_id": "frozen",
    "catalog": {"a": {"line": 1}},
}


def test_killed_process_can_resume_without_rescoring(tmp_path):
    script = """
import json, os, sys
from pathlib import Path
from evaluation.journal import Journal
with Journal(Path(sys.argv[1]),json.loads(sys.argv[2])) as j:
    j.warmup({"status":"ok"})
    with j.attempt("S01"):
        j.commit("S01", {"status":"model_timeout"})
    with j.attempt("S02"):
        os._exit(42)
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path), json.dumps(META)], check=False
    )
    assert result.returncode == 42
    assert len(read(tmp_path)[1]) == 1
    with Journal(tmp_path, META) as j:
        assert j.done("S01") and not j.done("S02")
        j.warmup({"status": "error"})
        with pytest.raises(ValueError), j.attempt("S01"):
            pass
        with j.attempt("S02"):
            j.commit("S02", {"status": "answered"})
    meta, rows = read(tmp_path)
    assert meta == META
    assert warmups(tmp_path) == [{"status": "ok"}, {"status": "error"}]
    assert [r["status"] for r in rows] == ["model_timeout", "answered"]
    assert rows[0]["retry_reason"] is None
    assert rows[1] == {
        "status": "answered",
        "query_id": "S02",
        "attempt": 2,
        "retry_reason": "interrupted",
        "run_id": "test",
        "config_id": "frozen",
    }


def test_reject_concurrent_writer_configuration_changes_and_bad_checksums(tmp_path):
    with Journal(tmp_path, META) as journal:
        with pytest.raises(BlockingIOError), Journal(tmp_path, META):
            pass
        with journal.attempt("S01"):
            journal.commit("S01", {"status": "ok"})
    with pytest.raises(ValueError), Journal(tmp_path, {**META, "catalog": {}}):
        pass
    record = tmp_path / "00000002.json"
    record.chmod(0o600)
    record.write_text(record.read_text().replace('"ok"', '"failed"'))
    with pytest.raises(ValueError):
        read(tmp_path)
    with pytest.raises(ValueError), Journal(tmp_path, META):
        pass


def test_missing_start_evidence_rejected(tmp_path):
    with Journal(tmp_path, META) as j, j.attempt("S01"):
        j.commit("S01", {})
    (tmp_path / "00000001.json").unlink()
    with pytest.raises(ValueError):
        read(tmp_path)
