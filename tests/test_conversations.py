import json

from fastapi.testclient import TestClient

from atlas.main import create_app
from scripts.sandbox import authenticated


def test_collection_defaults_and_names(client):
    assert client.get("/collections").json() == [{"id": 1, "name": "Library"}]
    for name in (" ", "a" * 81, "a\x00b"):
        assert client.post("/collections", json={"name": name}).status_code == 422
    assert client.post("/collections", json={"name": " Library "}).status_code == 409
    assert client.get("/collections/999/conversations").status_code == 404
    assert client.post("/search", json={"query": "x", "collection_id": 0}).status_code == 422
    assert client.post("/ask", json={"question": "x", "collection_id": 999}).status_code == 404


def test_same_name_manuals_never_mix_search_generation_or_history(
    client, test_settings, monkeypatch
):
    def create(name):
        return client.post("/collections", json={"name": name}).raise_for_status().json()["id"]

    def upload(cid, fact):
        return (
            client.post(f"/documents?collection_id={cid}", files={"file": ("guide.md", fact)})
            .raise_for_status()
            .json()
        )

    def reply(messages, schema):
        (source,) = json.loads(messages[-1]["content"])["evidence"]
        return json.dumps(
            {"claims": [{"source_id": 1, "claim": source["text"], "quote": source["text"]}]}
        )

    monkeypatch.setattr(client.app.state.models, "generate", reply, raising=False)
    question = "回放几秒？"
    empty = create("Empty")
    records = []
    for cid, seconds in [(1, 12), (create("Atlas 测试"), 45)]:
        fact = f"Maple replays {seconds} seconds."
        doc = upload(cid, fact)
        records.append((cid, fact, doc))
    assert client.post("/search", json={"query": question, "collection_id": empty}).json() == []
    no_sources = client.post("/ask", json={"question": question, "collection_id": empty}).json()
    assert no_sources["status"] == "empty_library"
    histories = []
    for cid, fact, doc in records:
        (hit,) = client.post(
            "/search", json={"query": question, "collection_id": cid, "top_k": 1}
        ).json()
        assert hit["text"] == fact and hit["document_id"] == doc["id"]
        result = client.post("/ask", json={"question": question, "collection_id": cid}).json()
        assert result["answer"] == f"{fact} [1]"
        root = f"/collections/{cid}/conversations"
        thread = client.post(root, json={"title": question}).raise_for_status().json()
        route = f"{root}/{thread['id']}/messages"
        message = client.post(route, json={"question": question}).raise_for_status().json()
        assert message["question"] == question
        assert message["answer"] == result["answer"]
        assert message["citations"] == result["citations"]
        assert client.get(root).json() == [thread]
        assert (
            client.get(f"/collections/{empty}/conversations/{thread['id']}/messages").status_code
            == 404
        )
        assert (
            client.post(route, json={"question": question, "collection_id": empty}).status_code
            == 422
        )
        histories.append((route, message))
    assert client.get(f"/collections/{empty}/conversations").json() == []
    first = records[0][-1]
    client.post(
        f"/documents/{first['id']}/versions", files={"file": ("guide.md", "New edition.")}
    ).raise_for_status()
    with TestClient(create_app(test_settings)) as api:
        authenticated(api, test_settings)
        for route, message in histories:
            assert api.get(route).json() == [message]
            cite = message["citations"][0]
            link = f"/documents/{cite['document_id']}/versions/{cite['version_id']}/chunks/{cite['chunk_id']}"
            assert api.get(link).json()["text"] == cite["excerpt"]
