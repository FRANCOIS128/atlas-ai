"""Only show edit controls for documents writable in the current collection."""

from kombu.exceptions import OperationalError

from atlas import jobs

ROUTE = "/collections/1/writable-documents"
MANUAL = {"file": ("field.txt", b"Cedar stores 52 frames.")}


def test_writable_tracks_live_grants_without_disclosing_other_collections(team):
    owner, editor, viewer = team.owner, team.editor, team.viewer
    doc = owner.post("/documents", files=MANUAL).raise_for_status().json()["id"]
    other = owner.post("/collections", json={"name": "Other"}).raise_for_status().json()["id"]
    owner.post(f"/documents?collection_id={other}", files=MANUAL).raise_for_status()
    owner.post(
        f"/documents?collection_id={team.other_collection}", headers=team.header, files=MANUAL
    ).raise_for_status()
    assert editor.get(ROUTE).raise_for_status().json() == [doc]
    assert viewer.get(ROUTE).raise_for_status().json() == []
    assert editor.get(ROUTE, headers=team.header).status_code == 404
    assert viewer.get(ROUTE, headers=team.header).status_code == 403
    policy = f"/documents/{doc}/permissions"
    for access in ("read", "write", None):
        grants = [{"user_id": team.writer_id, "access": access}] if access else []
        owner.post(policy, json={"restricted": True, "grants": grants}).raise_for_status()
        assert owner.get(ROUTE).raise_for_status().json() == [doc]
        assert editor.get(ROUTE).raise_for_status().json() == ([doc] if access == "write" else [])
    owner.delete(f"/documents/{doc}").raise_for_status()
    assert owner.get(ROUTE).raise_for_status().json() == []


def test_failed_import_can_be_retried_by_a_writer_without_an_active_version(team, monkeypatch):
    def offline(*args):
        raise OperationalError()

    monkeypatch.setattr(jobs, "publish", offline)
    job = team.editor.post("/imports", files=MANUAL).raise_for_status().json()
    assert job["status"] == "failed" and job["retryable"]
    assert team.editor.get(ROUTE).raise_for_status().json() == [job["document_id"]]
    assert team.viewer.get(ROUTE).raise_for_status().json() == []


def test_deleting_a_source_invalidates_other_readers_once(team):
    def revision():
        return team.viewer.get("/workspaces").raise_for_status().json()[0]["revision"]

    doc = team.owner.post("/documents", files=MANUAL).raise_for_status().json()["id"]
    before = revision()
    for _ in range(2):
        team.editor.delete(f"/documents/{doc}").raise_for_status()
        assert revision() == before + 1
