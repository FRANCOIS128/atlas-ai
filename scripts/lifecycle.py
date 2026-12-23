"""Verify versioned citations through HTTP with isolated storage, workers and real models."""

import re
import socket
import time
from io import BytesIO
from pathlib import Path

import pymupdf
from docx import Document

from atlas.config import Settings
from scripts.demo import SINGLE, api
from scripts.local_models import local_models
from scripts.sandbox import isolated_database
from scripts.test_worker import worker

REPLAY = "Skylark Recorder 的 Replay 缓冲区能保存多少秒视频？"
REPORTS = "Robin Console 的离线队列最多能存放多少份报告？"


def pdf_manual(seconds):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((60, 80), "Skylark Recorder exports MP4 files.")
        pdf.new_page().insert_text(
            (60, 80), f"Skylark Recorder stores {seconds} seconds of video in its Replay buffer."
        )
        return pdf.tobytes()


def word_manual():
    word = Document()
    word.add_heading("Robin Console", 1)
    word.add_heading("Offline storage", 2)
    word.add_paragraph("Robin Console stores up to 73 reports in its offline queue.")
    output = BytesIO()
    word.save(output)
    return output.getvalue()


def submit(client, filename, raw, document_id=None):
    params = {} if document_id is None else {"document_id": document_id}
    return (
        client.post("/imports", files={"file": (filename, raw)}, params=params)
        .raise_for_status()
        .json()
    )


def wait(client, job, process, expected="ready"):
    deadline = time.monotonic() + max(90, Settings().model_timeout * 3)
    while time.monotonic() < deadline:
        assert process.poll() is None, "Worker exited before completion."
        state = client.get(f"/imports/{job['id']}").raise_for_status().json()
        if state["status"] in {"ready", "failed"}:
            print("Import", state)
            assert state["status"] == expected, state
            return state
        time.sleep(0.25)
    raise TimeoutError(f"Import {job['id']} did not finish.")


def version_path(job):
    return f"/documents/{job['document_id']}/versions/{job['version_id']}"


def chunks(client, job):
    return client.get(f"/documents/{job['document_id']}/chunks").raise_for_status().json()


def verify_answer(result, job, value, locator):
    assert result["status"] == "answered", result
    assert re.search(r"[\u3400-\u9fff]", result["answer"])
    assert result["citations"]
    for citation in result["citations"]:
        assert citation["document_id"] == job["document_id"]
        assert citation["version_id"] == job["version_id"]
        assert all(citation[field] == target for field, target in locator.items())
        assert value in citation["excerpt"]
        assert any(
            re.search(rf"(?<!\d){value}(?!\d)", line)
            and line.endswith(f"[{citation['source_id']}]")
            for line in result["answer"].splitlines()
        )
    return result["citations"][0]


def ask(client, question, job, value, **locator):
    result = client.post("/ask", json={"question": question, "top_k": 1}).raise_for_status().json()
    print(question, result)
    citation = verify_answer(result, job, value, locator)
    url = f"{version_path(job)}/chunks/{citation['chunk_id']}"
    source = client.get(url).raise_for_status().json()
    assert source["text"] == citation["excerpt"]
    assert all(
        source[key] == citation[key]
        for key in ("version_id", "filename", "section", "page", "block", "line_start", "line_end")
    )
    return url


def ranked(client):
    return client.post("/search", json={"query": REPLAY, "top_k": 10}).raise_for_status().json()


def demonstrate():
    if not __debug__:
        raise RuntimeError("The lifecycle demo requires Python assertions.")
    with isolated_database() as settings, api(settings) as client:
        first = pdf_manual(24)
        updated = pdf_manual(58)
        docx = word_manual()
        markdown = Path("examples/finch.md").read_bytes()
        with worker(settings) as proc:
            v1 = wait(client, submit(client, "skylark.pdf", first), proc)
            again = submit(client, "skylark.pdf", first)
            assert again == v1 and len(chunks(client, v1)) == v1["chunk_count"] == 2
            print("Duplicate preserved job, version and both chunks.")
            word = wait(client, submit(client, "robin.docx", docx), proc)
            text = wait(client, submit(client, "finch.md", markdown), proc)
            for job, raw in [(v1, first), (word, docx), (text, markdown)]:
                assert client.get(version_path(job) + "/file").raise_for_status().content == raw
        old = ask(client, REPLAY, v1, "24", page=2)
        ask(
            client,
            REPORTS,
            word,
            "73",
            section="Robin Console / Offline storage",
            block=3,
            page=None,
        )
        ask(client, SINGLE, text, "20", line_start=5, line_end=5)
        # The API retains its working model. Only this temporary consumer gets a
        # bound but non-listening local port, so its real HTTP requests fail.
        with socket.socket() as closed:
            closed.bind(("127.0.0.1", 0))
            offline = settings.model_copy(update={"ollama_port": closed.getsockname()[1]})
            with worker(offline) as proc:
                pending = submit(client, "skylark.pdf", updated, v1["document_id"])
                failed = wait(client, pending, proc, "failed")
                assert failed["attempts"] == 3 and failed["retryable"]
                assert failed["step"] == "embedding" and failed["chunk_count"] == 2
        print("After failed update, active chunks", len(chunks(client, v1)))
        assert ask(client, REPLAY, v1, "24", page=2) == old
        assert {
            hit["version_id"] for hit in ranked(client) if hit["document_id"] == v1["document_id"]
        } == {v1["version_id"]}
        with worker(settings) as proc:
            retry = client.post(f"/imports/{failed['id']}/retry").raise_for_status().json()
            v2 = wait(client, retry, proc)
            assert v2["attempts"] == 4 and v2["version_id"] == failed["version_id"]
            assert submit(client, "skylark.pdf", updated, v1["document_id"]) == v2
        active = chunks(client, v2)
        assert len(active) == v2["chunk_count"] == failed["chunk_count"] == 2
        hits = [hit for hit in ranked(client) if hit["document_id"] == v1["document_id"]]
        assert len(hits) == 2 and {hit["version_id"] for hit in hits} == {v2["version_id"]}
        print("After retry, active chunks", [(c["id"], c["version_id"]) for c in active])
        new = ask(client, REPLAY, v2, "58", page=2)
        original = client.get(old).raise_for_status().json()
        print("Historical citation", old, original["text"])
        assert "24 seconds" in original["text"] and old != new
        assert client.get(version_path(v2) + "/file").raise_for_status().content == updated
        deleted = client.delete(f"/documents/{v1['document_id']}").raise_for_status().json()
        assert deleted == {"status": "deleted", "cleanup_pending": False}
        for url in (old, new, version_path(v1) + "/file", version_path(v2) + "/file"):
            code = client.get(url).status_code
            print("After deletion", url, code)
            assert code == 410
        remaining = ranked(client)
        assert {hit["document_id"] for hit in remaining} == {
            word["document_id"],
            text["document_id"],
        }
        print("Remaining hits", [(hit["filename"], hit["chunk_id"]) for hit in remaining])
        print("Lifecycle checks passed.")


if __name__ == "__main__":
    with local_models(Settings()):
        demonstrate()
