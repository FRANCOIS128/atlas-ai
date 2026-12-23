"""Check live access before delivering private files and version-specific text."""

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from atlas import documents

NAME = "sundial-restricted.txt"
MARKER = b"Sundial retains 47 backup slots. SRC-740"
UPLOAD = {"file": (NAME, MARKER)}


def restrict(team, document_id):
    team.owner.post(
        f"/documents/{document_id}/permissions", json={"restricted": True, "grants": []}
    ).raise_for_status()


def assert_denied(response, code):
    assert response.status_code == code
    assert NAME.encode() not in response.content
    assert MARKER not in response.content
    assert response.headers["cache-control"] == "no-store"


def test_known_source_ids_require_live_permission_even_for_tombstones(team):
    first = team.owner.post("/documents", files=UPLOAD).raise_for_status().json()
    doc = first["id"]
    root = f"/documents/{doc}"
    versions = root + "/versions"
    version = f"{versions}/{first['version_id']}"
    chunks = root + "/chunks"
    passage = team.viewer.get(chunks).raise_for_status().json()[0]
    source = f"{version}/chunks/{passage['id']}"
    team.owner.post(versions, files={"file": (NAME, b"Sundial revision two.")}).raise_for_status()
    routes = [versions, chunks, source, source + "/context", version + "/file"]
    for route in routes:
        response = team.viewer.get(route, follow_redirects=False)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert "location" not in response.headers
        if route == version + "/file":
            assert response.content == MARKER
        elif route.startswith(source):
            assert MARKER in response.content
        assert_denied(team.editor.get(route, headers=team.header), 404)

    restrict(team, doc)
    assert team.viewer.get("/documents").json() == []
    assert_denied(team.viewer.post(root + "/index"), 404)
    assert_denied(team.viewer.delete(root), 404)
    for route in routes:
        assert_denied(team.viewer.get(route), 404)
    team.owner.delete(root).raise_for_status()
    for route in routes:
        assert_denied(team.owner.get(route), 410)
        assert_denied(team.viewer.get(route), 404)


def test_document_lookup_cannot_run_without_an_actor(team):
    doc = team.owner.post("/documents", files=UPLOAD).raise_for_status().json()["id"]
    with Session(team.owner.app.state.engine) as db, pytest.raises(HTTPException) as error:
        documents.get_document(db, doc)
    assert error.value.status_code == 401


@pytest.mark.parametrize("event, code", [("restriction", 404), ("logout", 401)])
def test_download_rechecks_after_private_object_fetch(team, monkeypatch, event, code):
    first = team.owner.post("/documents", files=UPLOAD).raise_for_status().json()
    doc = first["id"]
    store = team.viewer.app.state.storage
    get = store.get

    def fetch_then_revoke(version):
        raw = get(version)
        assert raw == MARKER
        if event == "restriction":
            restrict(team, doc)
        else:
            team.viewer.post("/auth/logout").raise_for_status()
        return raw

    monkeypatch.setattr(store, "get", fetch_then_revoke)
    route = f"/documents/{doc}/versions/{first['version_id']}/file"
    assert_denied(team.viewer.get(route), code)
    assert team.owner.get(route).content == MARKER


@pytest.mark.parametrize("retry", [False, True])
def test_sync_result_withheld_after_permission_change(team, monkeypatch, retry):
    route = "/documents"
    if retry:
        doc = team.owner.post(route, files=UPLOAD).raise_for_status().json()["id"]
        route = f"/documents/{doc}/index"
    index = documents.index_document

    def restrict_after_index(*args):
        version = index(*args)
        restrict(team, version.document_id)
        return version

    monkeypatch.setattr(documents, "index_document", restrict_after_index)
    assert_denied(team.editor.post(route, files=None if retry else UPLOAD), 404)
    assert team.editor.get("/documents").json() == []


def test_loss_of_membership_during_cleanup_withholds_result(team, monkeypatch):
    doc = team.editor.post("/documents", files=UPLOAD).raise_for_status().json()["id"]
    store = team.editor.app.state.storage
    remove = store.remove_remainders

    def revoke_during_cleanup(document_id):
        remove(document_id)
        team.owner.delete(f"/workspaces/1/members/{team.writer_id}").raise_for_status()

    monkeypatch.setattr(store, "remove_remainders", revoke_during_cleanup)
    assert_denied(team.editor.delete(f"/documents/{doc}"), 403)
    assert team.owner.delete(f"/documents/{doc}").json()["cleanup_pending"] is False


def test_document_list_rechecks_after_loading_version_metadata(team, monkeypatch):
    doc = team.owner.post("/documents", files=UPLOAD).raise_for_status().json()["id"]
    info = documents.info

    def revoke_after_info(version):
        result = info(version)
        restrict(team, doc)
        return result

    monkeypatch.setattr(documents, "info", revoke_after_info)
    assert team.viewer.get("/documents").raise_for_status().json() == []
