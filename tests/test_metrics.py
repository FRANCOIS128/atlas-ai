import pytest

from experiments.metrics import score, summarize


def test_duplicate_uses_a_rank_but_cannot_earn_credit_twice():
    # The two relevant passages first appear at ranks 2 and 5.
    ranked = ["noise", "a", "a", "other", "b"]
    assert score(["a", "b"], ranked) == {
        "recall@1": 0,
        "recall@3": 0.5,
        "recall@5": 1,
        "hit@1": 0,
        "hit@3": 1,
        "hit@5": 1,
        "mrr@5": 0.5,
        "all@5": 1,
    }


def test_last_evidence_outside_cutoff_does_not_complete_a_comparison():
    result = score(["a", "b"], ["a", "a", "x", "y", "z", "b"])
    assert result["recall@5"] == 0.5
    assert result["all@5"] == 0
    assert result["mrr@5"] == 1


@pytest.mark.parametrize("ranked", [[], ["x"] * 5 + ["a"]])
def test_miss_has_zero_scores_and_no_multi_evidence_denominator(ranked):
    result = score(["a"], ranked)
    assert "all@5" not in result
    assert len(result) == 7
    assert set(result.values()) == {0}


def test_negative_cases_dont_contribute_even_if_candidates_exist():
    assert score([], ["noise"]) is None
    cases = [{"id": "N", "evidence": []}]
    assert summarize(cases, [{"id": "N", "ranked": []}]) == {}
    assert summarize(cases, []) == {}


def test_macro_averages_include_repeats_and_use_metric_specific_denominators():
    cases = [
        {"id": "A", "evidence": ["a", "b"]},
        {"id": "B", "evidence": ["c"]},
        {"id": "N", "evidence": []},
    ]
    rows = [
        {"id": "A", "ranked": ["x", "a", "b"], "ms": 17},
        {"id": "B", "ranked": ["c"]},
        {"id": "N", "ranked": ["x"]},
        {"id": "A", "ranked": ["a"]},
        {"id": "B", "ranked": []},
        {"id": "N", "ranked": []},
    ]
    result = summarize(cases, rows)
    assert result["recall@1"] == (0 + 1 + 0.5 + 0) / 4
    assert result["recall@5"] == (1 + 1 + 0.5 + 0) / 4
    assert result["mrr@5"] == (0.5 + 1 + 1 + 0) / 4
    assert result["all@5"] == (1 + 0) / 2
    assert result["hit@3"] == 3 / 4
