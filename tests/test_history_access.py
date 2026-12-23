import json
from uuid import uuid4

import pytest

from atlas import stream

FACT = "Maple records 38 seconds."
MARKER = "PINE_PRIVATE_760"
ROOT = "/collections/1/conversations"
BODY = {"question": "What does Maple record?"}
RAW = json.dumps({"claims": [{"source_id": 1, "quote": FACT, "claim": FACT}]})


def prepare(team, monkeypatch):
    ids = []
    for name, content in (("a.txt", FACT), ("b.txt", MARKER)):
        ids.append(
            team.owner.post("/documents", files={"file": (name, content)})
            .raise_for_status()
            .json()["id"]
        )
    monkeypatch.setattr(team.viewer.app.state.models, "generate", lambda *_: RAW, raising=False)
    thread = team.viewer.post(ROOT, json={"title": "Review"}).raise_for_status().json()["id"]
    return f"{ROOT}/{thread}", ids


def withdraw(team, doc):
    team.owner.post(
        f"/documents/{doc}/permissions", json={"restricted": True, "grants": []}
    ).raise_for_status()


@pytest.mark.parametrize("evidence", [0, 1])
def test_all_prompt_sources_guard_history_replay_and_cancellation(team, monkeypatch, evidence):
    path, docs = prepare(team, monkeypatch)
    client = team.viewer
    req = {**BODY, "request_id": str(uuid4())}
    assert FACT in client.post(path + "/messages", json=BODY).text
    assert FACT in client.post(path + "/stream", json=req).text
    assert len(client.get(path + "/messages").json()) == 2
    withdraw(team, docs[evidence])
    assert client.get(ROOT).json() == []
    for response in (
        client.get(path + "/messages"),
        client.post(path + "/stream", json=req),
        client.post(path + "/messages", json=BODY),
        client.post(path + "/messages/" + req["request_id"] + "/cancel"),
    ):
        assert response.status_code == 404
        assert MARKER not in response.text and FACT not in response.text
        assert "no-store" in response.headers["cache-control"]


@pytest.mark.parametrize("when", ["generation", "after_commit", "logout"])
def test_revoked_before_delivery_has_no_terminal_text(team, monkeypatch, when):
    path, docs = prepare(team, monkeypatch)
    client = team.viewer
    if when == "generation":

        def generate(*_):
            withdraw(team, docs[1])
            return RAW

        monkeypatch.setattr(client.app.state.models, "generate", generate)
    else:
        finish = stream.finish

        def intercept(*args):
            entry = finish(*args)
            if when == "logout":
                client.post("/auth/logout").raise_for_status()
            else:
                withdraw(team, docs[0])
            return entry

        monkeypatch.setattr(stream, "finish", intercept)
    result = client.post(path + "/stream", json={**BODY, "request_id": str(uuid4())})
    assert "event: revoked" in result.text
    assert FACT not in result.text and MARKER not in result.text and '"message":' not in result.text
