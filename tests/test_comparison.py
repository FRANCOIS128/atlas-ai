from collections import Counter

import pytest

from experiments.compare import plan
from experiments.devset import read_set
from experiments.report import aggregate, percentile


def test_plan_is_balanced_and_rotates():
    _, cases = read_set()
    timed = [(label, q["id"], n) for label, q, n in plan(cases) if n > 0]
    assert len(timed) == 48 * 3 * 6
    assert len(set(timed)) == len(timed)
    assert set(Counter(label for label, _, _ in timed).values()) == {144}
    assert timed[0][0] != timed[6][0]


def test_exclude_warmup_keep_failures_and_negative_counts():
    assert percentile([1, 3, 2, 4], 0.5) == 2
    cases = [
        {"id": "A", "kind": "conflict", "evidence": ["a", "b"]},
        {"id": "N", "kind": "unanswerable", "evidence": []},
    ]
    rows = []
    for label, q, n in plan(cases):
        rows.append(
            {
                "id": q["id"],
                "route": label,
                "pass": n,
                "ranked": ["a", "b"],
                "ms": 10 if n > 0 else 600,
                "stages": {"lookup": 2.5},
                "counts": {"terms": 5},
                "error": "timeout" if n == 1 else None,
                "degraded": "missing" if label == "rerank" else None,
            }
        )
    data = aggregate(cases, rows)
    dense = data["dense"]
    assert dense["p95"] == 10 and dense["first"] == 600
    assert dense["metrics"]["recall@5"] == pytest.approx(2 / 3)
    assert dense["negative_hits"] == 2 and dense["errors"] == 2
    assert data["rerank"]["metrics"] is None
    with pytest.raises(ValueError):
        aggregate(cases, rows[:-1])
    with pytest.raises(ValueError):
        aggregate(cases, rows + [rows[-1]])


def test_saved_run_rebuilds_from_rankings(tmp_path, monkeypatch):
    import json

    from experiments import report
    from experiments.devset import ROOT

    source = ROOT.parent / "results"
    monkeypatch.setattr(report, "OUTPUT", tmp_path)
    result = report.rebuild(source)
    assert result == json.loads((source / "summary.json").read_bytes())
    assert (tmp_path / "rankings.md").read_bytes() == (source / "rankings.md").read_bytes()
    baseline = json.loads((source / "dense.json").read_bytes())
    assert result["dense"]["metrics"] == baseline["summary"]
    reference = {r["id"]: r["ranked"] for r in baseline["rows"]}
    _, cases = read_set()
    visible = {q["id"]: q["scope"] for q in cases}
    for line in (source / "requests.jsonl").read_bytes().splitlines():
        row = json.loads(line)
        assert all(k.split(":")[0] in visible[row["id"]] for k in row["ranked"])
        if row["route"] == "dense":
            assert row["ranked"] == reference[row["id"]]
