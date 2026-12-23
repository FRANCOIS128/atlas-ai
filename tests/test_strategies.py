import json
import socket
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from atlas import rerank
from atlas.auth import provision
from atlas.database import engine_for
from atlas.main import create_app
from atlas.models import Ollama
from scripts.sandbox import authenticated, credentials, isolated_database


def stream(client, path, body):
    r = client.post(path, json=body).raise_for_status()
    return json.loads(r.text.strip().split("data: ")[-1])["message"]


@pytest.fixture
def run(client, monkeypatch):
    def reply(messages, schema):
        first = json.loads(messages[1]["content"])["evidence"][0]
        return json.dumps(
            {"claims": [{"source_id": 1, "quote": first["text"], "claim": first["text"]}]}
        )

    monkeypatch.setattr(client.app.state.models, "generate", reply, raising=False)
    root = "/collections/1/conversations"
    thread = client.post(root, json={"title": "Check"}).json()["id"]
    return f"{root}/{thread}"


@pytest.mark.parametrize("strategy", ["dense", "keyword", "rrf", "rerank"])
def test_matching_paths_and_immutable_retry_scope(client, run, strategy, monkeypatch, tmp_path):
    monkeypatch.setattr(rerank, "DIRECTORY", tmp_path)
    client.post(
        "/documents", files={"file": ("a.txt", "ZX-12 takes 22 seconds.")}
    ).raise_for_status()
    doc = client.post("/documents", files={"file": ("b.txt", "ZX-12 takes 11 seconds.")}).json()
    other = client.post("/collections", json={"name": "Other"}).json()["id"]
    options = {"strategy": strategy, "document_ids": [doc["id"]], "top_k": 1}
    search = client.post("/search", json={"query": "ZX-12", **options}).raise_for_status()
    (hit,) = search.json()
    assert hit["document_id"] == doc["id"]
    assert (
        client.post("/search", json={"query": "ZX-12", "collection_id": other, **options}).json()
        == []
    )
    question = {"question": "ZX-12", **options}
    body = {**question, "request_id": str(uuid4())}
    answers = [
        client.post("/ask", json=question).json(),
        client.post(run + "/messages", json=question).json(),
        stream(client, run + "/stream", body),
    ]
    for answer in answers:
        assert answer["status"] == "answered"
        assert answer["citations"][0]["chunk_id"] == hit["chunk_id"]
        info = answer["retrieval"]
        assert (
            info["used"]
            == search.headers["x-atlas-retrieval"]
            == ("rrf" if strategy == "rerank" else strategy)
        )
        assert (
            info["degraded"]
            == search.headers.get("x-atlas-degraded")
            == ("model_unavailable" if strategy == "rerank" else None)
        )
    assert stream(client, run + "/stream", body) == answers[-1]
    assert client.get(run + "/messages").json() == answers[1:]
    assert client.post(run + "/stream", json={**body, "document_ids": []}).status_code == 409


def test_keyword_no_match_and_rollback(client, run, monkeypatch):
    client.post("/documents", files={"file": ("manual.txt", "Rainfall.")}).raise_for_status()
    cfg = client.app.state.settings
    monkeypatch.setattr(cfg, "retrieval_strategy", "keyword")
    q = {"question": "hail"}
    assert client.post("/ask", json=q).json()["status"] == "insufficient_evidence"
    assert (
        stream(client, run + "/stream", {**q, "request_id": str(uuid4())})["status"]
        == "insufficient_evidence"
    )
    assert client.post("/ask", json={**q, "document_ids": []}).json()["status"] == "empty_library"
    monkeypatch.setattr(cfg, "force_dense", True)
    response = client.post("/search", json={"query": "hail", "strategy": "rerank"})
    assert response.headers["x-atlas-retrieval"] == "dense"
    assert response.headers["x-atlas-degraded"] == "forced_dense"
    assert client.post("/search", json={"query": "x", "strategy": "other"}).status_code == 422


def test_degraded_rerank_cannot_publish_invalid_citations(client, run, monkeypatch, tmp_path):
    monkeypatch.setattr(rerank, "DIRECTORY", tmp_path)
    monkeypatch.setattr(
        client.app.state.models,
        "generate",
        lambda *_: '{"claims":[{"source_id":1,"quote":"Made up","claim":"Fake"}]}',
    )
    client.post("/documents", files={"file": ("manual.txt", "Rainfall.")}).raise_for_status()
    q = {"question": "Rainfall", "strategy": "rerank"}
    failed = client.post("/ask", json=q)
    assert failed.json()["status"] == "invalid_citation"
    assert failed.headers.get("x-atlas-degraded") == "model_unavailable"
    assert failed.headers.get("x-atlas-retrieval") == "rrf"
    entry = stream(client, run + "/stream", {**q, "request_id": str(uuid4())})
    assert entry["status"] == "invalid_citation" and not entry["citations"]


def test_embedding_timeout_does_not_silently_change_strategy(client, run):
    client.post(
        "/documents", files={"file": ("guide.txt", "ZX-12 runs offline.")}
    ).raise_for_status()
    with socket.socket() as port:
        # Reserve a real loopback port without accepting connections.
        port.bind(("127.0.0.1", 0))
        port.listen(16)
        settings = client.app.state.settings.model_copy(
            update={"ollama_port": port.getsockname()[1], "model_timeout": 0.25}
        )
        client.app.state.models = Ollama(settings)
        for route in ("dense", "rrf", "rerank"):
            q = {"strategy": route, "question": "ZX-12"}
            assert (
                client.post("/search", json={"query": "ZX-12", "strategy": route}).status_code
                == 504
            )
            reply = client.post("/ask", json=q)
            assert reply.status_code == 504 and reply.json()["status"] == "model_timeout"
            entry = stream(client, run + "/stream", {**q, "request_id": str(uuid4())})
            assert entry["status"] == "model_timeout" and entry["citations"] == []
        result = client.post("/search", json={"query": "ZX-12", "strategy": "keyword"})
        assert result.headers["x-atlas-retrieval"] == "keyword" and len(result.json()) == 1


def test_legacy_history_replays_only_with_original_defaults():
    request_id = str(uuid4())
    with isolated_database("0007") as settings:
        cfg = Config("alembic.ini")
        cfg.attributes["database_name"] = settings.db_name
        cfg.attributes["legacy_owner"] = "steward"
        engine = engine_for(settings)
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    "INSERT INTO conversations(id,collection_id,title) VALUES (42,1,'Legacy')"
                )
                conn.exec_driver_sql(
                    "INSERT INTO messages(conversation_id,request_id,question,status,answer) "
                    "VALUES (42,%s,'Battery?','insufficient_evidence','No evidence.')",
                    (request_id,),
                )
            command.upgrade(cfg, "head")
            provision(settings, **credentials(settings, "steward"))
            with TestClient(create_app(settings)) as client:
                authenticated(client, settings, "steward")
                root = "/collections/1/conversations/42"
                (entry,) = client.get(root + "/messages").json()
                assert entry["answer"] == "No evidence." and entry["retrieval"] is None
                q = {"question": "Battery?", "request_id": request_id}
                assert stream(client, root + "/stream", q) == entry
                for change in ({"top_k": 1}, {"strategy": "keyword"}, {"document_ids": []}):
                    assert client.post(root + "/stream", json={**q, **change}).status_code == 409
        finally:
            engine.dispose()
