import pytest

from evaluation.data import load
from evaluation.metrics import claim_lines, contains, group_scores, metrics, summarize


def item(answerable, status, groups=None, ranks=None):
    return {
        "status": status,
        "answerable": answerable,
        "groups": groups or [],
        "ranks": ranks or [],
        "facts": [False] * len(groups or []),
        "citations": [],
        "claims": [],
        "invalid_hits": 0,
    }


def test_hand_denominators_and_duplicate_hits():
    groups = [["a.txt:1", "a.txt:3"], ["b.txt:1"]]
    # Rank 2 covers group A, the same hit at 3 and its alias at 4 earn no bonus.
    first = item(True, "answered", groups, ["z.txt:1", "a.txt:3", "a.txt:3", "a.txt:1", "b.txt:1"])
    first.update(facts=[True, False], citations=[True, False], claims=[True, False, False])
    second = item(True, "insufficient_evidence", [["x.txt:1"]])
    third = item(True, "model_timeout", groups, ["b.txt:1"])
    rows = [
        first,
        second,
        third,
        item(False, "insufficient_evidence"),
        item(False, "permission_denied"),
        item(False, "invalid_citation"),
        item(False, "empty_library"),
    ]
    scores = summarize(rows)
    expected = {
        "recall@1": (0.5, 3),
        "recall@3": (1, 3),
        "recall@5": (1.5, 3),
        "mrr@5": (1.5, 3),
        "multi_complete": (1, 2),
        "coverage": (1, 7),
        "answerable_coverage": (1, 3),
        "correct_refusal": (1, 4),
        "false_refusal": (1, 3),
        "literal_fact": (1, 5),
        "citation_integrity": (1, 2),
        "uncited": (2, 3),
    }
    for key, (num, den) in expected.items():
        assert scores["rates"][key] == {"numerator": num, "denominator": den, "value": num / den}
    assert scores["statuses"]["permission_denied"] == 1
    assert scores["no_observed_ranks"] == 5
    assert scores["empty_retrieval"] == 3
    assert group_scores(groups, ["b.txt:1"])["recall@1"] == 0.5


def test_empty_and_numeric_boundaries():
    assert all(
        r["denominator"] == 0 and r["value"] is None for r in summarize([])["rates"].values()
    )
    assert contains("温度是18度。", ["18"])
    assert not contains("118 18.4 2.18", ["18"])
    assert contains("Blue cap", ["lilac", "BLUE"])
    assert claim_lines("One [1]\nUnmarked.\nOther [3]") == [
        ("One", 1),
        ("Unmarked.", None),
        ("Other", 3),
    ]
    assert claim_lines("line [2]") == [("line", 2)]


def test_record_identity_and_partial_runs():
    data = load("smoke")
    q = data.cases[0]["id"]
    meta = {
        "dataset": data.fingerprint,
        "run_id": "example",
        "ids": [c["id"] for c in data.cases],
        "catalog": {},
        "config_id": "fixed",
    }
    row = {
        "query_id": q,
        "run_id": "example",
        "config_id": "fixed",
        "ranks": [],
        "status": "answered",
        "answer": "Not supported [37]",
        "citations": [],
    }
    output = metrics(data, meta, [row])
    assert output["missing"] == meta["ids"][1:]
    assert output["summary"]["rates"]["uncited"]["value"] == 1
    assert output["summary"]["rates"]["literal_fact"]["value"] == 0
    for bad in ([row, row], [{**row, "config_id": "wrong"}], [{**row, "query_id": "unknown"}]):
        with pytest.raises(ValueError):
            metrics(data, meta, bad)
