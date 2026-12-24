import copy

import pytest

from evaluation.journal import read
from evaluation.report import ARCHIVE
from scripts.reproduce import compare


def test_compare_keeps_errors_and_distinguishes_order_and_source_changes():
    meta, rows = read(ARCHIVE)
    actual = copy.deepcopy(rows)
    for row in actual:
        row["run_id"] = "second-run"
        row["ms"]["end_to_end"] += 10
    second = {**meta, "run_id": "second-run"}
    result = compare((meta, rows), (second, actual))
    assert result["matched"] == {"status": 8, "sources": 8, "ranks": 8, "answer": 8}
    assert result["questions"]["S01"]["status"] == ["invalid_citation", "invalid_citation"]
    actual[1]["citations"][0]["line_start"] += 1
    actual[2]["citations"][0]["version_id"] += 1
    actual[3]["ranks"].reverse()
    actual[4]["status"] = "model_timeout"
    actual[6]["answer"] = "Changed"
    changed = compare((meta, rows), (second, actual))
    assert changed["matched"] == {"status": 7, "sources": 6, "ranks": 7, "answer": 7}


def test_compare_requires_two_complete_matching_smoke_runs():
    meta, rows = read(ARCHIVE)
    for other in [
        meta,
        {**meta, "run_id": "new", "config_id": "wrong"},
        {**meta, "run_id": "new", "split": "holdout"},
    ]:
        with pytest.raises(ValueError):
            compare((meta, rows), (other, rows))
    for wrong in (rows[:-1], rows + [rows[0]], rows[::-1]):
        with pytest.raises(ValueError):
            compare((meta, rows), ({**meta, "run_id": "fresh"}, wrong))


def test_packaged_replay_is_offline_and_keeps_both_failures(tmp_path):
    import json

    from scripts.reproduce import replay

    assert replay(tmp_path)["observations"] == 876
    result = json.loads((tmp_path / "comparison.json").read_bytes())
    assert result["historical_failures"] == result["new_failures"] == 2
    assert result["matched"]["sources"] == result["n"] == 8
    assert sum(len(q["new_sources"]) for q in result["questions"].values()) == 6
    assert json.loads((tmp_path / "smoke.json").read_bytes())["status"] == "provisional"
