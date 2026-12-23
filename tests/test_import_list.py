"""Restore the newest import per document without replacing its active source."""

import pytest

from atlas import jobs

FIRST = {"file": ("ridge.md", b"Ridge keeps 18 snapshots.")}
SECOND = {"file": ("bay.md", b"Bay keeps 25 snapshots.")}


@pytest.fixture(autouse=True)
def local_queue(monkeypatch):
    monkeypatch.setattr(jobs, "publish", lambda *args: None)


def test_list_is_scoped_and_excludes_duplicates_and_deleted_documents(client):
    first = client.post("/imports", files=FIRST).raise_for_status().json()
    assert client.post("/imports", files=FIRST).json() == first
    assert client.get("/imports").json() == [dict(first, filename="ridge.md", number=1)]
    collection = client.post("/collections", json={"name": "Hiking"}).raise_for_status().json()
    route = f"/imports?collection_id={collection['id']}"
    assert client.get(route).json() == []
    other = client.post(route, files=FIRST).raise_for_status().json()
    client.delete(f"/documents/{first['document_id']}").raise_for_status()
    assert client.get("/imports?collection_id=1").json() == []
    assert client.get(route).json() == [dict(other, filename="ridge.md", number=1)]
    assert client.get("/imports?collection_id=987654").status_code == 404
    assert client.get("/imports?collection_id=0").status_code == 422


def test_latest_update_is_visible_while_old_version_is_searchable(client):
    app = client.app.state
    first = client.post("/imports", files=FIRST).raise_for_status().json()
    jobs.run_job(app.settings, first["id"], app.models)
    ready = client.get(f"/imports/{first['id']}").raise_for_status().json()
    assert ready["status"] == "ready" and ready["chunk_count"] == 1
    assert client.get("/imports").json() == [dict(ready, filename="ridge.md", number=1)]
    second = client.post("/imports", files=SECOND).raise_for_status().json()
    route = f"/imports?document_id={first['document_id']}"
    invalid = {"file": ("revised.md", b"# No body")}
    pending = client.post(route, files=invalid).raise_for_status().json()
    assert pending["status"] == "queued"
    assert client.get("/imports").json() == [
        dict(pending, filename="revised.md", number=2),
        dict(second, filename="bay.md", number=1),
    ]
    jobs.run_job(app.settings, pending["id"], app.models)
    failed = client.get(f"/imports/{pending['id']}").raise_for_status().json()
    assert failed["status"] == "failed" and failed["error"]
    assert client.get("/imports").json()[0] == dict(failed, filename="revised.md", number=2)
    (hit,) = client.post("/search", json={"query": "snapshots"}).raise_for_status().json()
    assert hit["version_id"] == first["version_id"]


def test_later_synchronous_version_hides_old_job(client):
    first = client.post("/imports", files=FIRST).raise_for_status().json()
    route = f"/documents/{first['document_id']}/versions"
    updated = client.post(route, files=SECOND).raise_for_status().json()
    assert updated["number"] == 2
    assert client.get("/imports").json() == []
    assert client.get(f"/imports/{first['id']}").json() == first
