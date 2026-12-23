"""Exercise interrupted uploads against real MinIO and isolated PostgreSQL."""

from hashlib import sha256
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from atlas import jobs
from atlas.main import create_app
from atlas.storage import StorageError
from scripts.sandbox import authenticated

FIRST = {"file": ("maple.md", b"Maple holds 12 samples.")}
UPDATE = {"file": ("maple.md", b"Maple holds 26 samples.")}


def keys(store, document_id):
    prefix = f"{store.settings.db_name}/{document_id}/"
    objects = store.client.list_objects(store.bucket, prefix=prefix, recursive=True)
    return {item.object_name for item in objects}


@pytest.mark.parametrize("background", [False, True])
def test_lost_ack_then_retry_leaves_only_committed_originals(client, monkeypatch, background):
    first = client.post("/documents", files=FIRST).raise_for_status().json()
    doc = first["id"]
    root = f"/documents/{doc}"
    route = f"/imports?document_id={doc}" if background else f"{root}/versions"
    store = client.app.state.storage
    put = store.put
    old = keys(store, doc)
    monkeypatch.setattr(jobs, "publish", lambda *args: None)

    def lost_ack(version, raw):
        put(version, raw)
        raise StorageError

    def offline(version):
        raise StorageError

    with monkeypatch.context() as patch:
        patch.setattr(store, "put", lost_ack)
        patch.setattr(store, "remove", offline)
        assert client.post(route, files=UPDATE).status_code == 503
        assert client.get(root + "/versions").json() == [first]
        assert client.get(f"{root}/versions/{first['version_id']}/file").content == FIRST["file"][1]

    second = client.post(route, files=UPDATE).raise_for_status().json()
    assert client.post(route, files=UPDATE).json() == second
    assert len(keys(store, doc) - old) == 1
    assert client.get(f"{root}/versions/{second['version_id']}/file").content == UPDATE["file"][1]
    assert client.delete(root).json()["cleanup_pending"] is False
    assert not keys(store, doc)


@pytest.mark.parametrize("route", ["/imports", "/documents"])
def test_restart_recovers_aborted_first_upload_but_skips_live_writes(
    client, monkeypatch, test_settings, route
):
    store = client.app.state.storage
    put = store.put
    attempted = []

    def abort(version, raw):
        put(version, raw)
        attempted.append(version.document_id)
        # A second API can start while the first still holds the upload transaction.
        with TestClient(create_app(test_settings)):
            assert keys(store, version.document_id) == {store.key(version)}
        raise RuntimeError("aborted after PUT")

    monkeypatch.setattr(store, "put", abort)
    with pytest.raises(RuntimeError, match="aborted after PUT"):
        client.post(route, files=FIRST)
    assert client.get("/documents").json() == []
    with TestClient(create_app(test_settings)):
        assert not keys(store, attempted[0])


def test_delete_retries_untracked_legacy_objects_within_exact_prefix(client, monkeypatch):
    first = client.post("/documents", files=FIRST).raise_for_status().json()
    doc = first["id"]
    root = f"/documents/{doc}"
    store = client.app.state.storage
    # Recreate an untracked pre-migration object and a similarly named sibling prefix.
    raw = UPDATE["file"][1]
    for target in (doc, doc * 10):
        orphan = SimpleNamespace(document_id=target, id=999999, fingerprint=sha256(raw).hexdigest())
        store.put(orphan, raw)
    sibling = keys(store, doc * 10)
    assert len(keys(store, doc)) == 2

    def offline(*args, **kwargs):
        raise StorageError

    with monkeypatch.context() as patch:
        patch.setattr(store.client, "list_objects", offline)
        assert client.delete(root).json()["cleanup_pending"] is True
    assert client.delete(root).json()["cleanup_pending"] is False
    assert not keys(store, doc)
    assert keys(store, doc * 10) == sibling
    store.remove(orphan)


def test_lost_ack_on_existing_version_preserves_the_original(client, monkeypatch, test_settings):
    first = client.post("/documents", files=FIRST).raise_for_status().json()
    original = f"/documents/{first['id']}/versions/{first['version_id']}/file"
    store = client.app.state.storage
    put = store.put

    def lost_ack(version, raw):
        put(version, raw)
        raise StorageError

    monkeypatch.setattr(store, "put", lost_ack)
    assert client.post("/documents", files=FIRST).status_code == 503
    with TestClient(create_app(test_settings)) as restarted:
        authenticated(restarted, test_settings)
        assert restarted.get(original).content == FIRST["file"][1]


def test_recording_a_pending_upload_does_not_wait_for_a_second_request_slot(client, test_settings):
    # Simulate the last request slot being occupied by the upload itself.
    engine = create_engine(
        test_settings.database_url, pool_size=1, max_overflow=0, pool_timeout=0.5
    )
    original = client.app.state.engine
    try:
        client.app.state.engine = engine
        assert client.post("/documents", files=FIRST).status_code == 200
    finally:
        client.app.state.engine = original
        engine.dispose()
