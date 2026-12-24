"""Serial, process-local observation of the authenticated FastAPI answer path."""

import argparse
import re
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from httpx2 import HTTPError

from atlas import answers
from atlas.main import create_app
from evaluation.data import admit, load
from evaluation.journal import Journal
from evaluation.protocol import ROOT, checksum, digest, live
from scripts.sandbox import authenticated, isolated_database

RUNS = Path(".cache/atlas-eval")
WARM = {"question": "How many towing hooks are approved for a ferry?", "collection_id": 1}
NORMAL = {"answered", "insufficient_evidence", "empty_library"}
ERRORS = {
    "model_timeout",
    "model_mismatch",
    "model_unavailable",
    "model_error",
    "source_changed",
    "invalid_citation",
}


def parameters(question):
    # Each locked question allows the entire isolated collection.
    return {"question": question["question"], "collection_id": 1}


def locator(row):
    return f"{row['filename']}:{row['line_start']}"


def index(client, manuals):
    catalog = {}
    for name, text in sorted(manuals.items()):
        body = text.encode()
        doc = client.post("/documents", files={"file": (name, body)}).raise_for_status().json()
        if doc["status"] != "indexed" or doc["number"] != 1:
            raise ValueError("Incomplete index")
        chunks = client.get(f"/documents/{doc['id']}/chunks").raise_for_status().json()
        for c in chunks:
            key = locator(c)
            if (
                key in catalog
                or c["filename"] != name
                or c["version_id"] != doc["version_id"]
                or c["line_start"] != c["line_end"]
                or text.splitlines()[c["line_start"] - 1] != c["text"]
            ):
                raise ValueError("Source mapping changed")
            catalog[key] = {
                "document_id": doc["id"],
                "chunk_id": c["id"],
                "file_hash": sha256(body).hexdigest(),
                **{
                    k: c[k]
                    for k in (
                        "filename",
                        "version_id",
                        "section",
                        "page",
                        "block",
                        "line_start",
                        "line_end",
                    )
                },
            }
    expected = {
        f"{name}:{n}"
        for name, text in manuals.items()
        for n, line in enumerate(text.splitlines(), 1)
        if line.strip()
    }
    if expected != set(catalog):
        raise ValueError("Missing source lines")
    return catalog


@contextmanager
def measure(times, key):
    start = perf_counter()
    try:
        yield
    finally:
        times[key] = (perf_counter() - start) * 1000


@contextmanager
def observe_usage(models, usage):
    """Record aggregate counters from the one embedding and chat call in Dense."""
    request = getattr(models, "request", None)
    if request is None:
        yield
        return

    def observed(endpoint, **payload):
        reply = request(endpoint, **payload)

        def count(name):
            value = reply.get(name)
            return value if type(value) is int and value >= 0 else None

        if endpoint in ("embed", "chat"):
            prefix = "embedding" if endpoint == "embed" else "chat"
            ns = count("load_duration")
            usage[prefix + "_load_ms"] = ns / 1_000_000 if ns is not None else None
            if endpoint == "embed":
                usage["embedding_tokens"] = count("prompt_eval_count")
            else:
                usage["prompt_tokens"] = count("prompt_eval_count")
                usage["generated_tokens"] = count("eval_count")
        return reply

    with patch.object(models, "request", observed):
        yield


def record(client, payload):
    times = {"rerank": None}
    usage = dict.fromkeys(
        (
            "embedding_tokens",
            "prompt_tokens",
            "generated_tokens",
            "chat_load_ms",
            "embedding_load_ms",
        )
    )
    selected, generate = answers.selected, answers.generate
    ranks = []

    def observe(*args):
        with measure(times, "retrieval"):
            hits, info = selected(*args)
        for hit in hits:
            rank = hit.model_dump(exclude={"text"})
            ranks.append({**rank, "locator": locator(rank), "text_hash": digest(hit.text)})
        return hits, info

    def generate_once(question, models, sources):
        if not sources:
            return generate(question, models, sources)
        with measure(times, "generation"):
            return generate(question, models, sources)

    code = None
    body = {}
    status = "service_failure"
    try:
        # Wrappers delegate exactly once and are removed before the next request.
        with (
            observe_usage(client.app.state.models, usage),
            patch.object(answers, "selected", observe),
            patch.object(answers, "generate", generate_once),
            measure(times, "end_to_end"),
        ):
            response = client.post("/ask", json=payload)
        code = response.status_code
        if code in (401, 403):
            status = "permission_denied"
        elif code in (408, 504):
            status = "model_timeout"
        else:
            body = response.json()
            if not isinstance(body, dict):
                body = {}
            candidate = body.get("status")
            if (code == 200 and candidate in NORMAL) or candidate in ERRORS:
                status = candidate
    except (ValueError, HTTPError):
        # Never serialize exception messages, request headers or host paths.
        status = "service_failure"
    times["first_answer"] = times.get("end_to_end") if status == "answered" else None
    return {
        "resources": usage,
        "http": code,
        "status": status,
        "failure": None if status in NORMAL else status,
        "ranks": ranks,
        "ms": times,
        "answer": body.get("answer", "") if status in NORMAL else "",
        "citations": body.get("citations", []) if status in NORMAL else [],
    }


def configuration(data, review, config):
    return {
        "freeze": digest(config),
        "dataset": data.fingerprint,
        "split": data.split,
        "review": review,
        "driver": digest(
            {
                name: checksum(ROOT / name)
                for name in ("run.py", "protocol.py", "data.py", "journal.py")
            }
        ),
    }


def execute(split, run_id, parent=RUNS, review_path=None, limit=None):
    if not re.fullmatch("[a-zA-Z0-9_-]{1,64}", run_id) or (limit is not None and limit < 1):
        raise ValueError("Invalid run name or limit")
    data = load(split)
    review = admit(data, review_path) if split == "holdout" else None
    config = live()
    ident = configuration(data, review, config)
    folder = parent / run_id
    with (
        isolated_database() as settings,
        TestClient(create_app(settings), raise_server_exceptions=False) as client,
    ):
        authenticated(client, settings)
        catalog = index(client, data.manuals)
        meta = {
            **ident,
            "config_id": digest(ident),
            "run_id": run_id,
            "ids": [q["id"] for q in data.cases],
            "catalog": catalog,
        }
        with Journal(folder, meta) as journal:
            pending = [q for q in data.cases if not journal.done(q["id"])]
            if not pending:
                return
            session = uuid4().hex
            warm = record(client, WARM)
            journal.warmup(
                {
                    "session": session,
                    **{k: warm[k] for k in ("status", "ms", "failure", "resources")},
                }
            )
            for i, q in enumerate(pending[:limit]):
                live()
                with journal.attempt(q["id"]):
                    result = record(client, parameters(q))
                    if result["status"] in NORMAL:
                        live()
                    journal.commit(q["id"], {**result, "session": session, "first": i == 0})
                    print(run_id, q["id"], result["status"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--run-id", required=True)
    cli.add_argument("--split", choices=["smoke", "holdout"], default="smoke")
    cli.add_argument("--labels", type=Path)
    cli.add_argument("--limit", type=int)
    args = cli.parse_args()
    execute(args.split, args.run_id, RUNS, args.labels, args.limit)
