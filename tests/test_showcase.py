import json

import pytest

from scripts.showcase import EDITIONS, GAP, QUESTION, TITLE, confirm, demonstrate, verify


def result():
    return {
        "status": "answered",
        "answer": "Finch R1 为 20 秒。[2]\nFinch R2 为 47 秒。[1]",
        "citations": [
            {
                "source_id": i,
                "filename": name,
                "line_start": 5,
                "line_end": 5,
                "excerpt": body.splitlines()[4],
            }
            for i, (name, body) in zip((2, 1), EDITIONS.items(), strict=True)
        ],
    }


def test_demo_tracks_versions_even_when_citations_are_out_of_order():
    verify(result())
    answer = result()
    answer["answer"] = "Finch R1 为 47 秒。[1]\nFinch R2 为 20 秒。[2]"
    with pytest.raises(ValueError):
        verify(answer)


@pytest.mark.parametrize(
    "field,value",
    [("line_start", 2), ("line_end", 6), ("excerpt", "an unrelated fact"), ("source_id", 1)],
)
def test_demo_rejects_moved_or_unrelated_sources(field, value):
    answer = result()
    answer["citations"][0][field] = value
    with pytest.raises(ValueError):
        verify(answer)


def test_repeat_setup_preserves_the_team_and_rejects_other_libraries(team):
    from fastapi.testclient import TestClient

    from atlas.auth import provision
    from atlas.main import create_app
    from scripts.sandbox import authenticated, credentials
    from scripts.showcase import library

    with (
        TestClient(create_app(team.settings)) as owner,
        TestClient(create_app(team.settings)) as reader,
    ):
        for client, name in [(owner, "demo-owner"), (reader, "demo-reader")]:
            provision(team.settings, **credentials(team.settings, name))
            authenticated(client, team.settings, name)
        cid = library(owner, reader)
        assert library(owner, reader) == cid
        assert reader.get("/collections").json() == [{"id": cid, "name": "Library"}]
        assert reader.post("/collections", json={"name": "Blocked"}).status_code == 403
        original = team.owner.get("/workspaces").json()
        with pytest.raises(RuntimeError, match="Unexpected workspace"):
            library(team.owner, reader)
        assert team.owner.get("/workspaces").json() == original


def test_english_demo_checks_units_and_edition_specific_sources():
    answer = result()
    with pytest.raises(ValueError):
        verify(answer, english=True)
    answer["answer"] = "R1 saves 20 seconds. [2]\nR2 saves 47 seconds. [1]"
    verify(answer, english=True)
    with pytest.raises(ValueError):
        verify(answer)
    answer["answer"] = "R1 saves 20 seconds. [1]\nR2 saves 47 seconds. [2]"
    with pytest.raises(ValueError):
        verify(answer, english=True)


def test_bilingual_demo_preserves_existing_history_and_reuses_both_chats(team, monkeypatch):
    requests = []

    def generate(messages, schema):
        payload = json.loads(messages[-1]["content"])
        question = payload["question"]
        requests.append(question)
        claims = []
        if "R1" in question:
            for source in payload["evidence"]:
                quote = source["text"]
                claim = quote
                if question == QUESTION:
                    claim = quote.replace("seconds", "秒")
                claims.append({"source_id": source["source_id"], "claim": claim, "quote": quote})
        return json.dumps({"claims": claims})

    owner = team.owner
    monkeypatch.setattr(owner.app.state.models, "generate", generate, raising=False)
    for name, body in EDITIONS.items():
        owner.post("/documents", files={"file": (name, body.encode())}).raise_for_status()

    chinese = demonstrate(owner, 1)
    previous = owner.get(chinese[0]).json()
    assert [r["question"] for r in previous] == [QUESTION, GAP]
    english = demonstrate(owner, 1, english=True)
    assert english[0] != chinese[0]
    assert [r["question"] for r in owner.get(english[0]).json()] == [
        "How many seconds of replay buffer do Finch Recorder R1 and R2 each save?",
        "What is the refund policy for Finch Recorder?",
    ]
    assert demonstrate(owner, 1) == chinese
    assert demonstrate(owner, 1, english=True) == english
    assert owner.get(chinese[0]).json() == previous
    assert len(requests) == 4
    for chat in (chinese, english):
        confirm(owner, team.viewer, *chat)
    threads = owner.get("/collections/1/conversations").json()
    assert {t["title"] for t in threads} == {TITLE, "Finch replay comparison (English)"}


def test_english_demo_does_not_append_to_an_unrelated_chat_with_the_same_title(client):
    root = "/collections/1/conversations"
    thread = client.post(root, json={"title": "Finch replay comparison (English)"}).json()
    url = f"{root}/{thread['id']}/messages"
    original = client.post(url, json={"question": "How do I update a manual?"}).raise_for_status()
    with pytest.raises(RuntimeError, match="Unrelated history"):
        demonstrate(client, 1, english=True)
    assert client.get(url).json() == [original.json()]
