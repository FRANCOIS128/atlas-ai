"""Exercise identical routes across principals, then withdraw live access."""

import json
import logging
from uuid import uuid4

import pytest


def inspect_response(result, status, *, contains=None, exclude=()):
    assert result.status_code == status
    assert "no-store" in result.headers["cache-control"]
    data = result.content
    if contains is not None and contains.encode() not in data:
        pytest.fail("Missing allowed marker", pytrace=False)
    if any(value.encode() in data for value in exclude):
        pytest.fail("A forbidden marker was returned", pytrace=False)


def test_workspace_matrix_and_repeated_requests(team, caplog, monkeypatch):
    caplog.set_level(logging.INFO)
    owner, writer, reader = team.owner, team.editor, team.viewer
    first, second, question = [f"CANARY_{uuid4().hex}" for _ in range(3)]

    def manual(client, collection, value, headers):
        return (
            client.post(
                "/documents",
                params={"collection_id": collection},
                headers=headers,
                files={"file": ("guide.md", f"Maple recorder {value}.")},
            )
            .raise_for_status()
            .json()
        )

    a = manual(writer, 1, first, {})
    b = manual(owner, team.other_collection, second, team.header)
    assert a["id"] != b["id"]

    def download(doc):
        return f"/documents/{doc['id']}/versions/{doc['version_id']}/file"

    def search(client, collection=1, headers=None):
        return client.post(
            "/search",
            headers=headers,
            json={
                "query": "Maple recorder",
                "collection_id": collection,
                "top_k": 1,
            },
        )

    # Warm the same process and URLs as another account, including the object proxy.
    for _ in range(2):
        inspect_response(
            search(writer, team.other_collection, team.header),
            200,
            contains=second,
            exclude=(first,),
        )
        inspect_response(
            writer.get(download(b), headers=team.header), 200, contains=second, exclude=(first,)
        )
        inspect_response(search(writer), 200, contains=first, exclude=(second,))
        inspect_response(writer.get(download(b)), 404, exclude=(first, second))
        inspect_response(reader.get(download(b), headers=team.header), 403, exclude=(first, second))
        inspect_response(search(reader), 200, contains=first, exclude=(second,))
        inspect_response(reader.get(download(a)), 200, contains=first, exclude=(second,))

    calls = []

    def generate(messages, schema):
        calls.append(json.dumps(messages))
        fact = f"Maple recorder {first}."
        return json.dumps({"claims": [{"claim": fact, "quote": fact, "source_id": 1}]})

    monkeypatch.setattr(reader.app.state.models, "generate", generate, raising=False)
    root = "/collections/1/conversations"
    thread = reader.post(root, json={"title": question}).raise_for_status().json()["id"]
    path = f"{root}/{thread}"
    body = {"question": "Maple recorder " + question, "request_id": str(uuid4())}
    inspect_response(
        reader.post(path + "/stream", json=body), 200, contains=first, exclude=(second,)
    )
    inspect_response(reader.get(path + "/messages"), 200, contains=first, exclude=(second,))
    inspect_response(writer.get(path + "/messages"), 404, exclude=(first, second, question))
    assert len(calls) == 1 and first in calls[0] and second not in calls[0]

    policy = f"/documents/{a['id']}/permissions"
    owner.post(policy, json={"restricted": True, "grants": []}).raise_for_status()
    excluded = (first, second, question)
    inspect_response(search(reader), 200, exclude=excluded)
    assert search(reader).json() == []
    inspect_response(reader.get(download(a)), 404, exclude=excluded)
    inspect_response(reader.get(root), 200, exclude=excluded)
    inspect_response(reader.get(path + "/messages"), 404, exclude=excluded)
    inspect_response(reader.post(path + "/stream", json=body), 404, exclude=excluded)
    inspect_response(
        reader.post("/ask", json={"question": body["question"]}), 200, exclude=excluded
    )
    assert len(calls) == 1
    # No bulk export API exists. A future exporter needs its own access tests.
    assert not any("export" in route for route in owner.app.openapi()["paths"])
    for url in ("/export", path + "/export", f"/documents/{a['id']}/export"):
        inspect_response(reader.get(url), 404, exclude=excluded)
    grants = [{"user_id": team.reader_id, "access": "read"}]
    owner.post(policy, json={"restricted": True, "grants": grants}).raise_for_status()
    inspect_response(reader.get(path + "/messages"), 200, contains=first, exclude=(second,))
    owner.delete(f"/workspaces/1/members/{team.reader_id}").raise_for_status()
    inspect_response(reader.get(download(a)), 403, exclude=excluded)
    inspect_response(search(reader), 403, exclude=excluded)
    inspect_response(reader.get(path + "/messages"), 403, exclude=excluded)
    team.assign(1, "reader", "viewer")
    inspect_response(reader.get(download(a)), 404, exclude=excluded)
    assert reader.get(root).json() == []
    if any(value in caplog.text for value in excluded):
        pytest.fail("A canary reached a log record", pytrace=False)
