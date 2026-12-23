import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from atlas.database import Chunk, DocumentVersion
from atlas.main import create_app
from scripts.sandbox import authenticated


def add(client, name, text):
    return client.post("/documents", files={"file": (name, text)})


def search(client, k=3):
    return client.post("/search", json={"query": "离线时能保存多少条消息？", "top_k": k})


def test_empty_limits_and_model_mismatch(client, engine):
    assert search(client).json() == []
    for k in (0, 11):
        assert search(client, k).status_code == 422
    assert client.post("/search", json={"query": "  "}).status_code == 422
    doc = add(client, "notes.txt", "First\n\nSecond").json()
    assert doc["status"] == "indexed"
    assert len(search(client, 1).json()) == 1
    with engine.begin() as conn:
        conn.execute(update(DocumentVersion).values(model="other"))
    assert search(client).status_code == 409
    assert client.post(f"/documents/{doc['id']}/index").status_code == 409


def test_failed_index_can_retry_atomically(client, engine, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(client.app.state.models, "embed", lambda texts: [[1.0]] * len(texts))
        response = add(client, "recap.md", "Text\n\nMore")
        assert response.status_code == 502
    (doc,) = client.get("/documents").json()
    assert doc["status"] == "failed"
    assert search(client).json() == []
    with Session(engine) as db:
        assert db.scalars(select(Chunk.embedding)).all() == [None, None]
    route = f"/documents/{doc['id']}/index"
    assert client.post(route).json()["status"] == "indexed"
    assert client.post(route).json()["id"] == doc["id"]
    assert len(search(client).json()) == 2


@pytest.mark.skipif(os.getenv("ATLAS_REAL") != "1", reason="requires local Ollama")
def test_real_cross_language_ranking(engine, test_settings):
    with TestClient(create_app(test_settings)) as client:
        authenticated(client, test_settings)
        assert search(client).json() == []
        for name, body in [
            ("messages", "The offline inbox can store up to 75 messages without a connection."),
            ("drafts", "The drafts folder stores 50 unsent drafts while offline."),
            ("screen", "The screen locks after four minutes of inactivity."),
        ]:
            assert add(client, name + ".md", f"# {name}\n\n{body}").status_code == 200
        rows = search(client).json()
        print([(r["filename"], round(r["score"], 5)) for r in rows])
        assert len(rows) == 3 and rows[0]["filename"] == "messages.md"
        assert rows[0]["line_start"] == 3 and "75 messages" in rows[0]["text"]
        assert rows[0]["score"] > rows[1]["score"] >= rows[2]["score"]
        assert [r["chunk_id"] for r in search(client, 1).json()] == [rows[0]["chunk_id"]]
        english = client.post(
            "/search", json={"query": "How many messages fit in the offline inbox?"}
        )
        assert english.json()[0]["filename"] == "messages.md"


def test_model_changes_mid_batch_are_not_published(client, engine, monkeypatch):
    ids = iter(["embed@v1", "embed@v2"])
    with monkeypatch.context() as m:
        m.setattr(client.app.state.models, "identity", lambda: next(ids))
        response = add(client, "batch.txt", "\n\n".join(f"Item {i}" for i in range(17)))
        assert response.status_code == 409
    with Session(engine) as db:
        assert db.scalars(select(Chunk.embedding)).all() == [None] * 17
    assert search(client).json() == []
    assert (
        add(client, "batch.txt", "\n\n".join(f"Item {i}" for i in range(17))).json()["status"]
        == "indexed"
    )
    assert len(client.get("/documents").json()) == 1
    assert len(search(client, 10).json()) == 10


def test_pending_documents_are_hidden_even_with_vectors(client, engine):
    add(client, "pending.txt", "Nothing published yet.")
    with engine.begin() as conn:
        conn.execute(update(DocumentVersion).values(status="pending", model=None))
    assert search(client).json() == []
    doc = client.get("/documents").json()[0]
    assert client.post(f"/documents/{doc['id']}/index").json()["status"] == "indexed"
    assert len(search(client).json()) == 1


def test_malformed_tags_preserve_failed_document(client, monkeypatch, test_settings):
    from atlas.models import Ollama

    backend = Ollama(test_settings)
    monkeypatch.setattr(backend, "request", lambda endpoint: {"models": [None]})
    client.app.state.models = backend
    assert add(client, "notes.md", "Sample.").status_code == 502
    assert client.get("/documents").json()[0]["status"] == "failed"


def test_wrong_model_with_valid_dimension_is_rejected(test_settings, monkeypatch):
    from fastapi import HTTPException

    from atlas.models import Ollama

    model = Ollama(test_settings)
    monkeypatch.setattr(
        model, "request", lambda *args, **kwargs: {"model": "other", "embeddings": [[1.0] * 1024]}
    )
    with pytest.raises(HTTPException) as error:
        model.embed(["text"])
    assert error.value.status_code == 409


def test_failed_update_does_not_hide_the_indexed_manual(client, monkeypatch):
    first = add(client, "manual.md", "Limit 14.").json()
    route = f"/documents/{first['id']}/versions"
    with monkeypatch.context() as m:
        m.setattr(client.app.state.models, "embed", lambda texts: [[]])
        failure = client.post(route, files={"file": ("manual.md", "Limit 24.")})
        assert failure.status_code == 502
    assert [hit["text"] for hit in search(client).json()] == ["Limit 14."]
    assert [item["status"] for item in client.get(route).json()] == ["indexed", "failed"]
    assert client.post(f"/documents/{first['id']}/index").json()["number"] == 2
    assert [hit["text"] for hit in search(client).json()] == ["Limit 24."]
