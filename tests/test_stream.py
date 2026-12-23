import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest
from fastapi import HTTPException

FACT = "Pine records 18 seconds."
BODY = {"question": "能录几秒？", "request_id": str(uuid4())}
RAW = json.dumps({"claims": [{"source_id": 1, "quote": FACT, "claim": "可录 18 秒。"}]})


def thread(client):
    root = "/collections/1/conversations"
    item = client.post(root, json={"title": "Pine"}).raise_for_status().json()
    return f"{root}/{item['id']}"


def events(response):
    assert response.headers["content-type"].startswith("text/event-stream")
    frames = []
    for seq, frame in enumerate(response.text.strip().split("\n\n"), 1):
        fields = dict(line.split(": ", 1) for line in frame.splitlines())
        data = json.loads(fields["data"])
        assert fields["event"] == data["type"]
        assert fields["id"] == f"{data['message_id']}:{seq}" and data["seq"] == seq
        frames.append(data)
    assert len({row["message_id"] for row in frames}) == 1
    assert all("message" not in row for row in frames[:-1])
    return frames


def test_stream_replay_verification_and_conflicting_request_ids(client, monkeypatch):
    root = thread(client)
    client.post("/documents", files={"file": ("pine.txt", FACT)}).raise_for_status()
    calls = []

    def answer(*args):
        calls.append(1)
        return RAW

    monkeypatch.setattr(client.app.state.models, "generate", answer, raising=False)
    first = events(client.post(root + "/stream", json=BODY))
    assert [row["type"] for row in first] == ["retrieval", "generation", "complete"]
    entry = first[-1]["message"]
    assert entry["answer"] == "可录 18 秒。 [1]" and entry["citations"][0]["excerpt"] == FACT
    again = events(client.post(root + "/stream", json=BODY))
    assert len(again) == 1 and again[0]["message"] == entry and calls == [1]
    assert client.get(root + "/messages").json() == [entry]
    assert client.post(root + "/stream", json=dict(BODY, question="Other?")).status_code == 409


def test_empty_collection_skips_generation(client):
    root = thread(client)
    data = events(client.post(root + "/stream", json=BODY))
    assert [row["type"] for row in data] == ["retrieval", "complete"]
    assert data[-1]["message"]["status"] == "empty_library"


@pytest.mark.parametrize("status", ["invalid_citation", "model_timeout", "insufficient_evidence"])
def test_only_checked_results_can_be_streamed(client, monkeypatch, status):
    root = thread(client)
    client.post("/documents", files={"file": ("pine.txt", FACT)}).raise_for_status()

    def generate(*args):
        if status == "model_timeout":
            raise HTTPException(504, "private error")
        return (
            '{"claims":[]}' if status == "insufficient_evidence" else RAW.replace(FACT, "unknown")
        )

    monkeypatch.setattr(client.app.state.models, "generate", generate, raising=False)
    r = client.post(root + "/stream", json=BODY)
    last = events(r)[-1]
    assert last["type"] == ("complete" if status == "insufficient_evidence" else "error")
    assert last["message"]["status"] == status and last["message"]["citations"] == []
    assert "private error" not in r.text and "unknown" not in r.text
    assert client.get(root + "/messages").json() == [last["message"]]


@pytest.mark.parametrize("action", ["cancel", "replace"])
def test_late_generation_cannot_publish_after_cancellation_or_replacement(
    client, monkeypatch, action
):
    root = thread(client)
    doc = client.post("/documents", files={"file": ("pine.txt", FACT)}).raise_for_status().json()
    entered, release = Event(), Event()

    def stall(*args):
        entered.set()
        assert release.wait(10)
        return RAW

    monkeypatch.setattr(client.app.state.models, "generate", stall, raising=False)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(client.post, root + "/stream", json=BODY)
        try:
            assert entered.wait(5)
            (row,) = client.get(root + "/messages").json()
            assert row["status"] == "interrupted" and not row["answer"]
            if action == "cancel":
                result = client.post(f"{root}/messages/{BODY['request_id']}/cancel")
                assert result.json()["status"] == "cancelled"
            else:
                client.post(
                    f"/documents/{doc['id']}/versions", files={"file": ("pine.txt", "Changed.")}
                ).raise_for_status()
        finally:
            release.set()
        last = events(pending.result())[-1]
    assert last["type"] == ("cancelled" if action == "cancel" else "error")
    entry = last["message"]
    assert entry["status"] == ("cancelled" if action == "cancel" else "source_changed")
    assert not entry["answer"] and entry["citations"] == []
    assert client.get(root + "/messages").json() == [entry]
