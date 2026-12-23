"""Revoke a real membership or document grant at specific import boundaries."""

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from atlas import jobs
from atlas.database import Chunk


@pytest.fixture
def manual(team, monkeypatch):
    monkeypatch.setattr(jobs, "publish", lambda *args: None)
    original = {"file": ("manual.md", "Beacon stores 14 readings.")}
    return team.owner.post("/documents", files=original).raise_for_status().json()


def submit(team, manual, count=1):
    files = {"file": ("manual.md", "\n\n".join(f"Update {n}." for n in range(count)))}
    return (
        team.editor.post("/imports", params={"document_id": manual["id"]}, files=files)
        .raise_for_status()
        .json()
    )


def progress(team, job):
    return team.owner.get(f"/imports/{job['id']}").raise_for_status().json()


def assert_old(team, manual):
    assert team.owner.get("/documents").raise_for_status().json() == [manual]


def restrict(team, manual):
    team.owner.post(
        f"/documents/{manual['id']}/permissions", json={"restricted": True, "grants": []}
    ).raise_for_status()


def test_removed_submitter_cannot_start_queued_job_or_retry(team, manual, monkeypatch):
    job = submit(team, manual)
    team.owner.delete(f"/workspaces/1/members/{team.writer_id}").raise_for_status()
    with monkeypatch.context() as patch:
        patch.setattr(jobs.ObjectStore, "get", lambda *_: pytest.fail("Read after removal"))
        jobs.run_job(team.settings, job["id"], team.editor.app.state.models)
    failed = progress(team, job)
    assert failed["status"] == "failed" and failed["retryable"]
    assert failed["chunk_count"] == 0 and failed["attempts"] == 1
    assert_old(team, manual)
    route = f"/imports/{job['id']}/retry"
    assert team.editor.post(route).status_code == 403
    team.owner.post(route).raise_for_status()
    jobs.run_job(team.settings, job["id"], team.owner.app.state.models)
    assert progress(team, job)["status"] == "ready"


def test_revocation_during_storage_read_stops_extraction(team, manual, monkeypatch):
    job = submit(team, manual)
    read = jobs.ObjectStore.get

    def revoke(store, version):
        data = read(store, version)
        restrict(team, manual)
        return data

    monkeypatch.setattr(jobs.ObjectStore, "get", revoke)
    monkeypatch.setattr(jobs, "parse_file", lambda *_: pytest.fail("Parsed after revocation"))
    jobs.run_job(team.settings, job["id"], team.editor.app.state.models)
    failed = progress(team, job)
    assert failed["status"] == "failed" and failed["chunk_count"] == 0
    assert team.editor.get(f"/imports/{job['id']}").status_code == 404
    assert_old(team, manual)


def test_role_downgrade_stops_next_embedding_batch_and_regrant_reuses_chunks(
    team, manual, monkeypatch
):
    job = submit(team, manual, count=17)
    models = team.editor.app.state.models
    embed = models.embed
    batches = []

    def downgrade(texts):
        batches.append(len(texts))
        team.assign(1, "writer", "viewer")
        return embed(texts)

    with monkeypatch.context() as patch:
        patch.setattr(models, "embed", downgrade)
        jobs.run_job(team.settings, job["id"], models)
    assert batches == [16]
    failed = progress(team, job)
    assert failed["status"] == "failed" and failed["retryable"]
    assert failed["attempts"] == 1 and failed["chunk_count"] == 17
    assert_old(team, manual)
    with team.owner.app.state.engine.connect() as conn:
        assert not conn.scalar(
            select(Chunk.id).where(
                Chunk.version_id == job["version_id"], Chunk.embedding.is_not(None)
            )
        )
    route = f"/imports/{job['id']}/retry"
    assert team.editor.post(route).status_code == 403
    team.assign(1, "writer", "editor")
    team.editor.post(route).raise_for_status()
    jobs.run_job(team.settings, job["id"], models)
    jobs.run_job(team.settings, job["id"], models)
    ready = progress(team, job)
    assert ready["status"] == "ready" and ready["attempts"] == 2
    assert ready["chunk_count"] == 17 and ready["version_id"] == job["version_id"]


def test_sync_grant_loss_at_final_model_check_prevents_publication(team, manual, monkeypatch):
    models = team.editor.app.state.models
    identity = models.identity
    calls = 0

    def revoke():
        nonlocal calls
        calls += 1
        if calls == 2:
            restrict(team, manual)
        return identity()

    monkeypatch.setattr(models, "identity", revoke)
    route = f"/documents/{manual['id']}"
    response = team.editor.post(f"{route}/versions", files={"file": ("manual.md", "Update.")})
    assert calls == 2 and response.status_code == 404
    assert_old(team, manual)
    assert team.editor.post(f"{route}/index").status_code == 404
    assert team.owner.post(f"{route}/index").raise_for_status().json()["number"] == 2


def test_model_outage_during_revocation_cannot_auto_requeue(team, manual, monkeypatch):
    job = submit(team, manual)
    models = team.editor.app.state.models

    def revoked(*_):
        restrict(team, manual)
        raise HTTPException(503, "Model unavailable.")

    monkeypatch.setattr(models, "embed", revoked)
    monkeypatch.setattr(jobs, "publish", lambda *_: pytest.fail("Requeued after revocation"))
    jobs.run_job(team.settings, job["id"], models)
    failed = progress(team, job)
    assert failed["status"] == "failed" and failed["retryable"]
    assert_old(team, manual)


def test_sync_logout_before_first_embedding_cancels_delivery(team, manual, monkeypatch):
    models = team.editor.app.state.models
    identity = models.identity

    def logout():
        team.editor.post("/auth/logout").raise_for_status()
        return identity()

    monkeypatch.setattr(models, "identity", logout)
    monkeypatch.setattr(models, "embed", lambda *_: pytest.fail("Embedded after logout"))
    response = team.editor.post(
        f"/documents/{manual['id']}/versions", files={"file": ("manual.md", "Update.")}
    )
    assert response.status_code == 401
    assert_old(team, manual)


@pytest.mark.parametrize("listing", [True, False])
def test_revocation_after_loading_import_metadata_withholds_progress(
    team, manual, monkeypatch, listing
):
    job = submit(team, manual)
    summarize = jobs.summarize

    def revoke(*args):
        result = summarize(*args)
        restrict(team, manual)
        return result

    monkeypatch.setattr(jobs, "summarize", revoke)
    if listing:
        assert team.editor.get("/imports").raise_for_status().json() == []
    else:
        assert team.editor.get(f"/imports/{job['id']}").status_code == 404
