import json

import pytest

from evaluation.resources import resources


def row(elapsed, *, first=False, status="answered", usage=None):
    return {
        "first": first,
        "status": status,
        "failure": status if status == "model_timeout" else None,
        "ms": {"end_to_end": elapsed, "first_answer": elapsed if status == "answered" else None},
        "resources": usage or {},
    }


def test_nearest_rank_and_first_queries_across_sessions():
    rows = [row(i, first=i in (1, 11)) for i in range(20, 0, -1)]
    summary = resources(rows, [row(800)])
    assert summary["all"]["ms"]["end_to_end"] == {
        "n": 20,
        "failures": 0,
        "p50": 10,
        "p95": 19,
        "small_sample": False,
    }
    assert summary["first"]["ms"]["first_answer"]["p95"] == 11
    assert summary["subsequent"]["n"] == 18
    assert summary["subsequent"]["ms"]["first_answer"]["small_sample"]
    assert summary["warmups"]["ms"]["end_to_end"]["p50"] == 800
    assert summary["cold_start"] == "unknown"


def test_abstentions_and_timeouts_keep_observed_costs_without_first_answers():
    rows = [
        row(30, usage={"generated_tokens": 0, "chat_load_ms": 0.5}),
        row(40, status="insufficient_evidence", usage={"generated_tokens": 6}),
        row(120000, status="model_timeout", usage={"embedding_tokens": 12}),
    ]
    rows[2]["ms"]["generation"] = 119000
    group = resources(rows, [])["all"]
    assert group["n"] == 3 and group["failures"] == 1
    assert group["ms"]["end_to_end"]["p95"] == 120000
    assert group["ms"]["first_answer"]["n"] == 1
    assert group["ms"]["generation"]["failures"] == 1
    assert group["ms"]["chat_load_ms"]["p50"] == 0.5
    assert group["tokens"]["generated_tokens"] == {"n": 2, "sum": 6}
    assert group["tokens"]["embedding_tokens"] == {"n": 1, "sum": 12}
    assert group["tokens"]["prompt_tokens"] == {"n": 0, "sum": None}
    assert group["ms"]["rerank"]["p50"] is None


def test_empty_measurements_remain_unknown():
    report = resources([], [])
    assert report["all"]["ms"]["first_answer"]["p95"] is None
    assert report["all"]["n"] == 0
    assert report["cost"] is report["energy"] is report["memory"] is None
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("invalid", [float("inf"), float("nan"), -1, True])
def test_invalid_duration_exposes_bad_record(invalid):
    with pytest.raises(ValueError):
        resources([row(invalid)], [])


def test_reject_invented_response_timing_and_invalid_token_count():
    ignored = row(5, status="insufficient_evidence")
    ignored["ms"]["first_answer"] = 2
    with pytest.raises(ValueError, match="first-answer"):
        resources([ignored], [])
    with pytest.raises(ValueError, match="generated_tokens"):
        resources([row(1, usage={"generated_tokens": -1})], [])
