import json
from types import SimpleNamespace

import pytest

from evaluation.run import record


@pytest.mark.parametrize("status", ["answered", "invalid_citation", "insufficient_evidence"])
def test_reported_usage_and_first_valid_response(status):
    calls = []

    def request(endpoint, **kwargs):
        calls.append(endpoint)
        return {
            "embed": {"prompt_eval_count": 7, "load_duration": 2_000_000},
            "chat": {
                "prompt_eval_count": 170,
                "eval_count": 0,
                "load_duration": 400_000,
                "message": "omit me",
            },
        }[endpoint]

    models = SimpleNamespace(request=request)

    def post(path, json):
        models.request("embed", input=["omit me"])
        assert models.request("chat", messages=[])["message"] == "omit me"
        return SimpleNamespace(
            status_code=200 if status != "invalid_citation" else 502,
            json=lambda: {"status": status, "answer": "ok" if status == "answered" else ""},
        )

    client = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(models=models)), post=post)
    r = record(client, {})
    assert models.request is request and calls == ["embed", "chat"]
    assert r["resources"] == {
        "prompt_tokens": 170,
        "generated_tokens": 0,
        "embedding_tokens": 7,
        "chat_load_ms": 0.4,
        "embedding_load_ms": 2,
    }
    assert r["ms"]["first_answer"] == (r["ms"]["end_to_end"] if status == "answered" else None)
    assert r["ms"]["rerank"] is None and "omit me" not in json.dumps(r)


def test_no_usage_invented_on_deadline():
    models = SimpleNamespace(
        request=lambda endpoint: {"eval_count": False, "prompt_eval_count": -1}
    )

    def post(path, json):
        models.request("chat")
        return SimpleNamespace(status_code=504)

    r = record(
        SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(models=models)), post=post), {}
    )
    assert r["failure"] == "model_timeout" and r["ms"]["end_to_end"] > 0
    assert not any(v is not None for v in r["resources"].values())
    assert r["ms"]["first_answer"] is None


def test_first_answer_follows_product_validation(client, monkeypatch):
    from evaluation.data import load
    from evaluation.run import index, parameters

    data = load("smoke")
    index(client, data.manuals)

    def copy_first(messages, schema):
        item = json.loads(messages[1]["content"])["evidence"][0]
        return json.dumps(
            {"claims": [{"quote": item["text"], "source_id": 1, "claim": item["text"]}]}
        )

    monkeypatch.setattr(client.app.state.models, "generate", copy_first, raising=False)
    result = record(client, parameters(data.cases[0]))
    assert result["status"] == "answered"
    ms = result["ms"]
    assert ms["first_answer"] == ms["end_to_end"] > ms["generation"] + ms["retrieval"]
    assert result["resources"]["prompt_tokens"] is None
