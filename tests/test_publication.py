from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas import jobs
from atlas.database import Chunk, Document
from atlas.main import create_app
from atlas.storage import StorageError
from scripts.sandbox import authenticated

ORIGINAL = {"file": ("orbit.md", b"Orbit saves 14 clips.")}
UPDATE = {"file": ("orbit.md", b"Orbit saves 36 clips.")}


def search(client):
    return client.post("/search", json={"query": "How many clips?"}).raise_for_status().json()


def test_delete_hides_sources_before_object_cleanup_and_rejects_late_work(
    client, engine, test_settings, monkeypatch
):
    sent = []
    monkeypatch.setattr(jobs, "publish", lambda settings, key, delay=0: sent.append(key))
    doc = client.post("/documents", files=ORIGINAL).raise_for_status().json()
    root = f"/documents/{doc['id']}"
    (hit,) = search(client)
    source = f"{root}/versions/{hit['version_id']}"
    citation = f"{source}/chunks/{hit['chunk_id']}"
    assert client.get(citation).json()["text"] == "Orbit saves 14 clips."
    route = f"/imports?document_id={doc['id']}"
    pending = client.post(route, files=UPDATE).raise_for_status().json()
    assert pending["status"] == "queued" and sent == [pending["id"]]

    storage = client.app.state.storage

    def objects():
        prefix = f"{test_settings.db_name}/{doc['id']}/"
        return {
            o.object_name
            for o in storage.client.list_objects(storage.bucket, prefix=prefix, recursive=True)
        }

    originals = objects()
    assert len(originals) == 2

    def offline(version):
        # Check visibility from a separate transaction while MinIO is unavailable.
        with engine.connect() as connection:
            assert connection.scalar(select(Document.deleted).where(Document.id == doc["id"]))
        raise StorageError

    with monkeypatch.context() as patch:
        patch.setattr(storage, "remove", offline, raising=False)
        result = client.delete(root).raise_for_status().json()
    assert result == {"status": "deleted", "cleanup_pending": True}
    assert objects() == originals
    for url in (citation, f"{source}/file", f"{root}/chunks"):
        assert client.get(url).status_code == 410
    assert client.post(f"{root}/versions", files=UPDATE).status_code == 410
    assert client.post(route, files=UPDATE).status_code == 410
    assert client.post(f"/imports/{pending['id']}/retry").status_code == 410
    jobs.run_job(test_settings, sent[0], client.app.state.models)
    assert client.get("/documents").json() == [] and search(client) == []
    with engine.connect() as connection:
        assert connection.scalar(select(Chunk.id).where(Chunk.document_id == doc["id"])) is None

    replacement = client.post("/documents", files=ORIGINAL).raise_for_status().json()
    assert replacement["id"] != doc["id"] and replacement["version_id"] != doc["version_id"]
    assert client.delete(root).json() == {"status": "deleted", "cleanup_pending": False}
    assert not objects()
    jobs.run_job(test_settings, sent[0], client.app.state.models)
    assert client.get(citation).status_code == 410
    assert client.get(f"{source}/file").status_code == 410
    (current,) = search(client)
    assert current["document_id"] == replacement["id"]
    new_file = f"/documents/{replacement['id']}/versions/{replacement['version_id']}/file"
    assert client.get(new_file).content == ORIGINAL["file"][1]


def test_failed_dispatch_is_retryable_without_reupload(client, test_settings, monkeypatch):
    def disconnected(*args):
        raise OSError("internal broker details")

    monkeypatch.setattr(jobs, "publish", disconnected)
    doc = client.post("/documents", files=ORIGINAL).raise_for_status().json()
    request = f"/imports?document_id={doc['id']}"
    failed = client.post(request, files=UPDATE).raise_for_status().json()
    assert failed["status"] == "failed" and failed["step"] == "dispatch"
    assert (
        failed["retryable"] and failed["error"] and "internal broker details" not in failed["error"]
    )
    route = f"/imports/{failed['id']}"
    assert client.get(route).json() == failed
    assert [h["text"] for h in search(client)] == ["Orbit saves 14 clips."]

    sent = []
    monkeypatch.setattr(jobs, "publish", lambda settings, key, delay=0: sent.append(key))
    retry = client.post(f"{route}/retry").raise_for_status().json()
    assert retry["status"] == "queued" and retry["version_id"] == failed["version_id"]
    assert sent == [failed["id"]]
    jobs.run_job(test_settings, sent[0], client.app.state.models)
    ready = client.get(route).json()
    assert ready["status"] == "ready" and ready["chunk_count"] == 1
    (current,) = search(client)
    assert (
        current["version_id"] == failed["version_id"] and current["text"] == "Orbit saves 36 clips."
    )


def test_pending_cleanup_survives_restart_and_is_scoped(client, test_settings, monkeypatch):
    other = client.post("/collections", json={"name": "Other"}).raise_for_status().json()["id"]
    pending = "/documents/cleanup-pending"

    def offline(*args):
        raise StorageError

    def remove(collection, name):
        doc = (
            client.post(
                f"/documents?collection_id={collection}", files={"file": (name, b"One clip.")}
            )
            .raise_for_status()
            .json()
        )
        assert client.delete(f"/documents/{doc['id']}").json()["cleanup_pending"]
        return {"id": doc["id"], "filename": name}

    with monkeypatch.context() as patch:
        patch.setattr(client.app.state.storage, "remove", offline)
        first = remove(1, "one.md")
        second = remove(1, "two.md")
        separate = remove(other, "one.md")
    with TestClient(create_app(test_settings)) as reopened:
        authenticated(reopened, test_settings)
        assert reopened.get(pending).json() == [first, second]
        assert reopened.get(pending, params={"collection_id": other}).json() == [separate]
        assert reopened.get(pending, params={"collection_id": 2147483647}).status_code == 404
        assert reopened.get("/documents").json() == []
        assert not reopened.delete(f"/documents/{first['id']}").json()["cleanup_pending"]
        assert reopened.get(pending).json() == [second]
        assert reopened.get(pending, params={"collection_id": other}).json() == [separate]
