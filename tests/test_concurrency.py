from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from atlas import jobs


@pytest.mark.parametrize("action", ["publish", "delete"])
def test_slow_previous_job_cannot_undo_a_new_publication_or_deletion(
    client, test_settings, monkeypatch, action
):
    monkeypatch.setattr(jobs, "publish", lambda *args: None)
    entered, release = Event(), Event()
    models = client.app.state.models
    original = models.embed

    def pause(texts):
        if "Second draft" in texts[0]:
            entered.set()
            assert release.wait(12)
        return original(texts)

    monkeypatch.setattr(models, "embed", pause)
    first = client.post("/documents", files={"file": ("a.md", "Initial 21.")}).json()
    root = f"/documents/{first['id']}"
    route = f"/imports?document_id={first['id']}"
    draft = client.post(route, files={"file": ("a.md", "Second draft 32.")}).json()
    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(jobs.run_job, test_settings, draft["id"], models)
        try:
            assert entered.wait(6)
            assert (
                client.post("/search", json={"query": "current"}).json()[0]["text"] == "Initial 21."
            )
            if action == "delete":
                assert client.delete(root).is_success
            else:
                newer = client.post(f"{root}/versions", files={"file": ("a.md", "Final 54.")})
                assert newer.is_success and newer.json()["number"] == 3
        finally:
            release.set()
        task.result(timeout=10)
    hits = client.post("/search", json={"query": "current"}).json()
    assert [h["text"] for h in hits] == ([] if action == "delete" else ["Final 54."])
    if action == "delete":
        assert client.get(f"{root}/chunks").status_code == 410
    else:
        assert client.get(f"/imports/{draft['id']}").json()["step"] == "superseded"


@pytest.mark.parametrize("change", ["update", "delete"])
def test_ask_discards_a_draft_when_sources_change_during_generation(client, monkeypatch, change):
    import json

    entered, release = Event(), Event()
    previous = "Aster keeps 21 clips."
    first = client.post("/documents", files={"file": ("aster.md", previous)}).json()
    root = f"/documents/{first['id']}"

    def generate(*args):
        entered.set()
        assert release.wait(12)
        return json.dumps({"claims": [{"source_id": 1, "quote": previous, "claim": previous}]})

    monkeypatch.setattr(client.app.state.models, "generate", generate, raising=False)
    question = "How many clips does Aster keep?"
    with ThreadPoolExecutor(max_workers=1) as pool:
        request = pool.submit(client.post, "/ask", json={"question": question})
        try:
            assert entered.wait(6)
            if change == "delete":
                assert client.delete(root).is_success
            else:
                assert client.post(
                    f"{root}/versions", files={"file": ("aster.md", "Aster keeps 32 clips.")}
                ).is_success
        finally:
            release.set()
        response = request.result(timeout=10)
    assert response.status_code == 409
    assert response.json() == {"status": "source_changed", "answer": "", "citations": []}
    assert previous not in response.text
    hits = client.post("/search", json={"query": question}).json()
    assert [hit["text"] for hit in hits] == (
        [] if change == "delete" else ["Aster keeps 32 clips."]
    )
