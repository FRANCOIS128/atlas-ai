import shutil
from pathlib import Path

import pytest

from evaluation.data import load
from evaluation.evidence import inventory, seal, verify
from evaluation.journal import read
from evaluation.metrics import metrics

EVIDENCE = Path("evaluation/results")


def test_smoke_against_hand_count():
    folder = EVIDENCE / "smoke-v1"
    verify(folder)
    meta, rows = read(folder)
    results = metrics(load("smoke"), meta, rows)
    assert results["missing"] == []
    assert [r["query_id"] for r in rows if r["failure"]] == ["S01", "S06"]
    assert all(r["attempt"] == 1 for r in rows)
    rates = results["summary"]["rates"]
    expected = {
        "recall@1": (5, 6),
        "recall@3": (6, 6),
        "recall@5": (6, 6),
        "mrr@5": (6, 6),
        "multi_complete": (2, 2),
        "coverage": (4, 8),
        "answerable_coverage": (4, 6),
        "literal_fact": (6, 8),
        "correct_refusal": (2, 2),
        "false_refusal": (0, 6),
        "citation_integrity": (6, 6),
        "uncited": (0, 6),
    }
    for key, (n, d) in expected.items():
        assert rates[key] == {"numerator": n, "denominator": d, "value": n / d}


def test_seal_complete_and_detect_truncated_tail(tmp_path):
    folder = tmp_path / "smoke-v1"
    shutil.copytree(EVIDENCE / "smoke-v1", folder)
    seal(folder)
    assert inventory(folder).stat().st_mode & 0o222 == 0
    with pytest.raises(FileExistsError):
        seal(folder)
    max(folder.glob("0*.json")).rename(tmp_path / "absent")
    with pytest.raises(ValueError, match="inventory"):
        verify(folder)
    with pytest.raises(ValueError, match="incomplete"):
        seal(folder)


@pytest.mark.parametrize("pilot,n", [("pilot-3", 2), ("pilot-5", 1)])
def test_pilot_evidence_is_separate(pilot, n):
    folder = EVIDENCE / pilot
    verify(folder)
    _, rows = read(folder)
    assert len(rows) == n and rows[0]["status"] == "invalid_citation"
    with pytest.raises(ValueError, match="incomplete"):
        seal(folder)
