"""Exercise a real worker crash with only Ollama replaced by a loopback fixture."""

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from time import monotonic, sleep

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas import jobs
from atlas.database import Chunk
from atlas.main import create_app
from scripts.sandbox import authenticated, isolated_database
from scripts.test_worker import worker


@contextmanager
def block_first_embedding(settings):
    reached = Event()
    release = Event()
    model = settings.embedding_model

    class ModelHandler(BaseHTTPRequestHandler):
        def reply(self, data):
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != "/api/tags":
                return self.send_error(404)
            self.reply({"models": [{"name": model, "digest": "worker-test"}]})

        def do_POST(self):
            if self.path != "/api/embed":
                return self.send_error(404)
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if not reached.is_set():
                reached.set()
                release.wait(30)
                return
            vectors = [[1.0] + [0.0] * 1023 for _ in payload["input"]]
            self.reply({"model": model, "embeddings": vectors})

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), ModelHandler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield settings.model_copy(update={"ollama_port": server.server_port}), reached
        finally:
            release.set()
            server.shutdown()
            thread.join(timeout=2)


def submit(api, name, body):
    response = api.post("/imports", files={"file": (name, body)})
    assert response.status_code == 202, response.text
    return response.json()


def wait_ready(api, job_id, process, deadline):
    while True:
        row = api.get(f"/imports/{job_id}").raise_for_status().json()
        if row["status"] == "ready":
            return row
        assert process.poll() is None and row["status"] != "failed" and monotonic() < deadline, row
        sleep(0.1)


def chunk_ids(api, version_id):
    with api.app.state.engine.connect() as connection:
        return connection.scalars(
            select(Chunk.id).where(Chunk.version_id == version_id).order_by(Chunk.position)
        ).all()


def test_worker_crash_after_chunk_commit_reuses_chunks_on_retry_and_redelivery():
    with (
        isolated_database() as db,
        block_first_embedding(db) as (settings, reached),
        TestClient(create_app(settings)) as api,
    ):
        authenticated(api, settings)
        job = submit(api, "horizon.md", "# Horizon\nSaves 32 clips.\n\nArchives weekly.")
        assert job["status"] == "queued"
        check_recovery(api, job, settings, reached)


def check_recovery(api, job, settings, reached):
    deadline = monotonic() + 30
    route = f"/imports/{job['id']}"
    version = job["version_id"]
    with worker(settings) as process:
        assert reached.wait(12), "The worker never requested an embedding"
        state = api.get(route).raise_for_status().json()
        assert state["status"] == "processing" and state["step"] == "embedding"
        original = chunk_ids(api, version)
        assert len(original) == state["chunk_count"] == 2
        process.kill()
        process.wait(timeout=5)

    assert api.post("/search", json={"query": "clips"}).json() == []
    retry = api.post(f"{route}/retry").raise_for_status().json()
    assert retry["id"] == job["id"] and retry["status"] == "queued"
    with worker(settings) as replacement:
        result = wait_ready(api, job["id"], replacement, deadline)
        assert result["attempts"] == 2 and result["chunk_count"] == 2
        jobs.publish(settings, job["id"])
        # A subsequent job on this single-consumer queue proves the duplicate was consumed.
        marker = submit(api, "marker.txt", "Independent queue marker.")
        wait_ready(api, marker["id"], replacement, deadline)
        done = api.get(route).raise_for_status().json()
        assert done["status"] == "ready" and done["attempts"] == 2 and done["chunk_count"] == 2
        assert chunk_ids(api, version) == original
        hits = api.post("/search", json={"query": "clips"}).raise_for_status().json()
        assert sorted(h["chunk_id"] for h in hits if h["version_id"] == version) == sorted(original)
