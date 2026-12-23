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
