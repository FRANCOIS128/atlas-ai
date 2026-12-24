import json

import pytest
from fastapi import HTTPException

from evaluation.data import load
from evaluation.run import execute, index, parameters, record


def test_runner_uses_the_actual_ask_and_filters_labels(client, monkeypatch):
    data = load("smoke")
    catalog = index(client, data.manuals)
    q = data.cases[0]
    payload = parameters(q)
    assert payload == {"question": q["question"], "collection_id": 1}
    seen = []

    def generate(messages, schema):
        seen.append(messages)
        return '{"claims":[]}'

    monkeypatch.setattr(client.app.state.models, "generate", generate, raising=False)
    row = record(client, payload)
    assert row["status"] == "insufficient_evidence" and row["http"] == 200
    assert len(row["ranks"]) == 5
    assert row["ms"]["retrieval"] > 0 and row["ms"]["generation"] > 0
    assert len(seen) == 1
    sent = json.loads(seen[0][1]["content"])
    assert set(sent) == {"question", "evidence"}
    for hit, entry in zip(row["ranks"], sent["evidence"], strict=True):
        assert entry["text"] == data.passage(hit["locator"])
        assert catalog[hit["locator"]]["chunk_id"] == hit["chunk_id"]
        assert set(entry) == {"text", "source_id", "section", "filename"}

    def timeout(*args):
        raise HTTPException(504, "private detail")

    monkeypatch.setattr(client.app.state.models, "generate", timeout)
    result = record(client, payload)
    assert result["status"] == "model_timeout" and len(result["ranks"]) == 5
    assert "private detail" not in json.dumps(result)
    client.post("/auth/logout")
    assert record(client, payload)["status"] == "permission_denied"


def test_block_unreviewed_inputs_before_execution(tmp_path):
    with pytest.raises(ValueError, match="Human review"):
        execute("holdout", "blocked", tmp_path, None)
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError):
        execute("smoke", "../bad", tmp_path, None)
