"""Exercise the public API over loopback, including a real process restart."""

import os
import re
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx2 as http

from atlas.config import Settings
from scripts.local_models import local_models
from scripts.sandbox import authenticated, isolated_database

MANUALS = {
    name: Path(f"examples/{name}.md").read_text(encoding="utf-8") for name in ("finch", "heron")
}
SINGLE = "Finch Recorder 按下 Replay 时会保存最近多少秒的视频？"
COMPARE = "请分别说明 Finch Recorder 和 Heron Recorder 按 Replay 时各保存多少秒视频。"
UNSUPPORTED = "Finch Recorder 的退款期限是多少天？"


@contextmanager
def api(settings: Settings, *, visual_lab=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(
        os.environ, ATLAS_DB_NAME=settings.db_name, ATLAS_PORT=str(port), ATLAS_LOG_LEVEL="WARNING"
    )
    module = "visual.serve" if visual_lab else "atlas.main"
    server = subprocess.Popen([sys.executable, "-m", module], env=env)
    try:
        with http.Client(
            base_url=f"http://127.0.0.1:{port}",
            timeout=settings.model_timeout * 3 + 10,
            trust_env=False,
        ) as client:
            for _ in range(150):
                if server.poll() is not None:
                    raise RuntimeError("Demo API exited during startup.")
                try:
                    if client.get("/ready").is_success:
                        break
                except http.TransportError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Demo API did not become ready.")
            yield authenticated(client, settings)
    finally:
        if server.poll() is None:
            server.terminate()
        server.wait(timeout=20)


def upload(client, manuals):
    documents = []
    for name, body in manuals.items():
        response = client.post("/documents", files={"file": (name + ".md", body)})
        response.raise_for_status()
        doc = response.json()
        assert doc["status"] == "indexed"
        documents.append(doc)
    assert client.get("/documents").json() == documents
    return documents


def check_claims(result, expected):
    assert result["status"] == "answered", result
    for product, seconds in expected.items():
        matches = [
            c
            for c in result["citations"]
            if c["filename"] == product.lower() + ".md"
            and product in c["excerpt"]
            and f"{seconds} seconds" in c["excerpt"]
        ]
        assert matches, product
        value = rf"(?<!\d){seconds}\s*秒"
        assert any(
            product in line and re.search(value, line) and line.endswith(f"[{c['source_id']}]")
            for c in matches
            for line in result["answer"].splitlines()
        ), result


def run_question(client, question, manuals, expected):
    print(f"\nQ: {question}")
    hits = client.post("/search", json={"query": question}).raise_for_status().json()
    print("Ranking:", [(h["filename"], h["chunk_id"], round(h["score"], 5)) for h in hits])
    response = client.post("/ask", json={"question": question})
    result = response.json()
    print(result["status"], result["answer"])
    response.raise_for_status()
    if not expected:
        assert result["status"] == "insufficient_evidence" and not result["citations"]
        return
    check_claims(result, expected)
    for c in result["citations"]:
        hit = hits[c["source_id"] - 1]
        assert all(
            hit[key] == c[key]
            for key in ("chunk_id", "document_id", "filename", "section", "line_start", "line_end")
        )
        lines = manuals[Path(c["filename"]).stem].splitlines()
        raw = "\n".join(lines[c["line_start"] - 1 : c["line_end"]])
        assert raw == c["excerpt"] == hit["text"]
        print(
            f"[{c['source_id']}] {c['filename']} | {c['section']} | "
            f"lines {c['line_start']}-{c['line_end']} | chunk {c['chunk_id']} | {raw}"
        )


def main():
    if not __debug__:
        raise RuntimeError("Demo checks require Python assertions.")
    with isolated_database() as settings:
        with api(settings) as client:
            docs = upload(client, MANUALS)
            assert upload(client, MANUALS) == docs
            print("Repeated upload preserved both document IDs.")
        with api(settings) as client:
            assert client.get("/documents").json() == docs
            print("Fresh API process found both documents.")
            run_question(client, SINGLE, MANUALS, {"Finch": 20})
            run_question(client, COMPARE, MANUALS, {"Finch": 20, "Heron": 90})
            run_question(client, UNSUPPORTED, MANUALS, {})
    changed = {"finch": MANUALS["finch"].replace("20 seconds", "47 seconds")}
    with isolated_database() as settings, api(settings) as client:
        upload(client, changed)
        run_question(client, SINGLE, changed, {"Finch": 47})
    print("Demo checks passed.")


if __name__ == "__main__":
    with local_models(Settings()):
        main()
