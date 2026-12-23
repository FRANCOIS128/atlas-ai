"""Document identity and import jobs stay within the selected collection."""

import pytest

from atlas import jobs

GUIDE = {"file": ("guide.md", b"Juniper stores 19 reports.")}
UPDATE = {"file": ("guide.md", b"Juniper stores 42 reports.")}


def test_unknown_collection_cannot_fall_back_to_default(client):
    client.post("/documents", files=GUIDE).raise_for_status()
    assert client.get("/documents?collection_id=987654").status_code == 404
    for route in ("/documents", "/imports"):
        assert client.post(route + "?collection_id=987654", files=GUIDE).status_code == 404
        assert client.post(route + "?collection_id=0", files=GUIDE).status_code == 422
    assert client.get("/documents?collection_id=-1").status_code == 422


@pytest.mark.parametrize("route", ["/documents", "/imports"])
def test_identical_files_are_deduplicated_only_in_their_collection(client, route, monkeypatch):
    monkeypatch.setattr(jobs, "publish", lambda *args: None)
    second = client.post("/collections", json={"name": "Travel"}).raise_for_status().json()["id"]
    scope = f"?collection_id={second}"
    first = client.post(route, files=GUIDE).raise_for_status().json()
    assert client.get("/documents" + scope).json() == []
    other = client.post(route + scope, files=GUIDE).raise_for_status().json()
    assert first["version_id"] != other["version_id"]
    assert first["id"] != other["id"]
    assert client.post(route + "?collection_id=1", files=GUIDE).json() == first
    assert client.post(route + scope, files=GUIDE).json() == other
    (original,) = client.get("/documents").json()
    (copy,) = client.get("/documents" + scope).json()
    assert original["id"] != copy["id"]
    assert original["version_id"] == first["version_id"]
    assert copy["version_id"] == other["version_id"]


def test_updates_inherit_the_parent_and_reject_conflicting_collection(client, monkeypatch):
    monkeypatch.setattr(jobs, "publish", lambda *args: None)
    second = client.post("/collections", json={"name": "Travel"}).raise_for_status().json()["id"]
    scope = f"?collection_id={second}"
    doc = client.post("/documents" + scope, files=GUIDE).raise_for_status().json()
    versions = f"/documents/{doc['id']}/versions"
    background = f"/imports?document_id={doc['id']}"
    assert client.post(versions + "?collection_id=1", files=UPDATE).status_code == 404
    assert client.post(background + "&collection_id=1", files=UPDATE).status_code == 404
    assert client.get(versions).json() == [doc]
    updated = client.post(versions, files=UPDATE).raise_for_status().json()
    job = client.post(background, files=UPDATE).raise_for_status().json()
    assert job["version_id"] == updated["version_id"]
    assert updated["number"] == 2
    assert client.get("/documents").json() == []
    assert client.get("/documents" + scope).json() == [updated]
