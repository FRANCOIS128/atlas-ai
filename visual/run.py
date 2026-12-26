"""One measured pass through the local authenticated Atlas API."""

import json
import sys
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient

from atlas.answers import Answer
from atlas.main import create_app
from evaluation.protocol import digest, frozen, inventory, product
from scripts.sandbox import authenticated, isolated_database
from visual.protocol import lock


def inputs(qid, document):
    if qid not in lock()["questions"]:
        raise ValueError("Unknown visual request")
    return {"document_ids": [document["id"]], "top_k": 5, "strategy": "dense"}


def check_hit(hit, doc):
    if (hit["filename"], hit["document_id"], hit["version_id"]) != (
        doc["filename"],
        doc["id"],
        doc["version_id"],
    ) or not hit["page"]:
        raise ValueError("Out of scope result")


def elapsed(start):
    return round((perf_counter() - start) * 1000, 3)


def read_answer(response):
    """Keep structured model failures in the trial and preserve transport failures."""
    try:
        payload = response.json()
        Answer.model_validate(payload)
        return payload
    except ValueError:
        # Outside the handler, neither exception chains nor journals carry the body.
        pass
    response.raise_for_status()
    raise ValueError("Invalid answer response.")


def measure(client, arm, route, files, manifest):
    spec = lock()
    doc = (
        client.post("/documents", files={"file": ("warm.txt", b"The sample cover is green.")})
        .raise_for_status()
        .json()
    )
    warm = (
        client.post(
            "/ask",
            json={"question": "What color is the sample cover?", "document_ids": [doc["id"]]},
        )
        .raise_for_status()
        .json()
    )
    if warm["status"] != "answered":
        raise RuntimeError("Warm-up failed")
    docs = {}
    start = perf_counter()
    for name, raw in files.items():
        before = perf_counter()
        response = client.post(route, files={"file": (name, raw, "application/pdf")})
        doc = response.raise_for_status().json()
        ms = elapsed(before)
        if doc["number"] != 1 or doc["status"] != "indexed":
            raise ValueError("Unindexed trial")
        chunks = client.get(f"/documents/{doc['id']}/chunks").raise_for_status().json()
        docs[name] = {**doc, "index_ms": ms, "chunks": chunks}
    print("Imported", len(docs), "documents in", elapsed(start), "ms", flush=True)
    rows = []
    for qid, (_, query) in spec["questions"].items():
        name = manifest["cases"][qid]["file"]
        doc = docs[name]
        shared = inputs(qid, doc)
        results = client.post("/search", json={"query": query, **shared}).raise_for_status().json()
        before = perf_counter()
        response = client.post("/ask", json={"question": query, **shared})
        latency = elapsed(before)
        answer = read_answer(response)
        for hit in results + answer["citations"]:
            check_hit(hit, doc)
            passage = next((c for c in doc["chunks"] if c["id"] == hit["chunk_id"]), None)
            if (
                not passage
                or passage["text"] != hit.get("excerpt", hit.get("text"))
                or hit["page"] != passage["page"]
            ):
                raise ValueError("Document passage mismatch")
        rows.append(
            {
                "id": qid,
                "ms": latency,
                "http": response.status_code,
                "ranking": [h["chunk_id"] for h in results],
                "response": answer,
            }
        )
        print(qid, answer["status"], latency, flush=True)
    return {
        "arm": arm,
        "protocol": digest(spec),
        "corpus": digest(manifest),
        "docs": docs,
        "rows": rows,
    }


def execute(output, arm="text", route="/documents", factory=create_app):
    from visual.corpus import files, manifest

    if product() != frozen()["product_hash"]:
        raise ValueError("Live visual comparison requires the frozen backend. See README.")
    fixed = manifest()
    if output.exists():
        raise ValueError("Check frozen fixture hashes and use a fresh output path")
    payloads = files()
    with isolated_database() as settings, TestClient(factory(settings)) as client:
        cfg = frozen()
        if inventory(settings) != (cfg["models"], cfg["ollama"]):
            raise ValueError("Local model inventory differs from control")
        authenticated(client, settings)
        report = measure(client, arm, route, payloads, fixed)
        with client.app.state.engine.connect() as conn:
            report["database"] = list(
                conn.exec_driver_sql(
                    "SELECT current_setting('server_version'),extversion FROM pg_extension WHERE extname='vector'"
                ).one()
            )
        report["models"] = cfg["models"]
    output.parent.mkdir(exist_ok=True, parents=True)
    with output.open("x") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    execute(Path(sys.argv[1]))
