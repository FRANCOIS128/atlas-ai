import pytest
from fastapi import HTTPException


def test_async_api_available(client):
    assert client.get("/imports/987000").json() == {"detail": "Unknown import."}
    response = client.post("/imports", files={"file": ("bad.txt", b"%PDF-1.5\n%%EOF")})
    assert response.status_code == 415


@pytest.fixture
def queue(monkeypatch):
    from atlas import jobs

    sent = []
    monkeypatch.setattr(jobs, "publish", lambda settings, key, delay=0: sent.append((key, delay)))
    return sent


def process(client, job):
    from atlas.jobs import run_job

    state = client.app.state
    run_job(state.settings, job["id"], state.models)
    return client.get(f"/imports/{job['id']}").json()


def test_async_dedup_and_duplicate_delivery(client, queue):
    data = {"file": ("file.md", "North.\n\nSouth.")}
    result = client.post("/imports", files=data)
    assert result.status_code == 202
    job = result.json()
    assert job["status"] == "queued" and job["chunk_count"] == 0
    assert client.post("/imports", files=data).json() == job
    assert queue == [(job["id"], 0)]
    assert client.post(f"/documents/{job['document_id']}/index").status_code == 409
    ready = process(client, job)
    assert ready["status"] == "ready" and ready["chunk_count"] == 2
    assert process(client, job) == ready
    assert client.post(f"/imports/{job['id']}/retry").json() == ready
    assert client.post("/imports", files=data).json() == ready
    assert len(queue) == 1


def test_transient_error_backoff_is_bounded_and_retry_preserves_chunks(client, queue, monkeypatch):
    job = client.post("/imports", files={"file": ("test.md", "A fact.")}).json()

    def offline(*args):
        raise HTTPException(503, "sensitive text")

    with monkeypatch.context() as patch:
        patch.setattr(client.app.state.models, "embed", offline)
        for delay in [2, 4]:
            state = process(client, job)
            assert state["status"] == "queued" and queue[-1] == (job["id"], delay)
        state = process(client, job)
        assert state["status"] == "failed" and state["attempts"] == 3 and len(queue) == 3
        assert "sensitive" not in state["error"]
        assert state["chunk_count"] == 1 and state["retryable"]
    assert client.post(f"/imports/{job['id']}/retry").json()["status"] == "queued"
    assert process(client, job)["status"] == "ready"
    assert len(client.get(f"/documents/{job['document_id']}/chunks").json()) == 1


def test_bad_format_has_actionable_failure_without_auto_retry(client, queue):
    job = client.post("/imports", files={"file": ("broken.pdf", b"%PDF-1.7\nfailed\n%%EOF")}).json()
    failed = process(client, job)
    assert failed["status"] == "failed" and not failed["retryable"]
    assert failed["error"] and len(queue) == 1
    assert client.post(f"/imports/{job['id']}/retry").status_code == 409
    assert client.post("/search", json={"query": "broken"}).json() == []


def test_switching_to_txt_does_not_reuse_a_failed_markdown_job(client, queue):
    raw = b"# Station"
    bad = client.post("/imports", files={"file": ("only.md", raw)}).raise_for_status().json()
    failed = process(client, bad)
    assert failed["status"] == "failed" and not failed["retryable"]
    route = f"/imports?document_id={bad['document_id']}"
    text = client.post(route, files={"file": ("only.TXT", raw)}).raise_for_status().json()
    assert text["id"] != bad["id"] and text["version_id"] != bad["version_id"]
    ready = process(client, text)
    assert ready["status"] == "ready" and ready["chunk_count"] == 1
    assert client.post(route, files={"file": ("copy.txt", raw)}).json() == ready
    assert len(queue) == 2
    assert client.get(f"/imports/{bad['id']}").json() == failed
