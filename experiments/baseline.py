"""Run exact search on an isolated index with no generation calls."""

import json
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from atlas.database import DocumentVersion
from atlas.main import create_app
from atlas.retrieval import INSTRUCTION, Query, retrieve
from experiments.devset import ROOT, digest, read_set
from experiments.metrics import summarize
from scripts.local_models import local_models
from scripts.sandbox import authenticated, isolated_database, retrieval_actor


@dataclass
class Index:
    documents: dict[str, int]
    labels: dict[tuple[int, int], str]

    def query(self, case):
        return Query(query=case["query"], document_ids=[self.documents[k] for k in case["scope"]])

    def ranks(self, hits):
        return [self.labels[h.version_id, h.chunk_id] for h in hits]


def import_index(client):
    manifest, cases = read_set()
    index = Index({}, {})
    for path in sorted((ROOT / "manuals").glob("*.txt")):
        data = path.read_bytes()
        doc = client.post("/documents", files={"file": (path.name, data)}).raise_for_status().json()
        vid = doc["version_id"]
        with Session(client.app.state.engine) as db:
            version = db.get(DocumentVersion, vid)
            if version.fingerprint != manifest["sha256"]["manuals/" + path.name]:
                raise ValueError("Unexpected indexed content")
        index.documents[path.stem] = doc["id"]
        lines = data.decode().splitlines()
        expected = {i: line for i, line in enumerate(lines, 1) if line.strip()}
        chunks = client.get(f"/documents/{doc['id']}/chunks").raise_for_status().json()
        for chunk in chunks:
            line = chunk["line_start"]
            if (
                chunk["version_id"] != vid
                or chunk["line_end"] != line
                or expected.pop(line, None) != chunk["text"]
            ):
                raise ValueError("Inconsistent paragraph mapping")
            index.labels[vid, chunk["id"]] = f"{path.stem}:{line}"
        if expected:
            raise ValueError("Missing indexed paragraph")
    if not {e for q in cases for e in q["evidence"]} <= set(index.labels.values()):
        raise ValueError("Unresolved evidence")
    return index


@contextmanager
def corpus():
    with (
        isolated_database() as settings,
        local_models(settings),
        TestClient(create_app(settings)) as client,
    ):
        authenticated(client, settings)
        actor = retrieval_actor(client)
        yield import_index(client), client.app.state.engine, client.app.state.models, actor


def configuration(models):
    return {
        "scope_version": "workspace-grants-v1",
        "manifest": digest(ROOT / "manifest.json"),
        "embedding": models.identity(),
        "instruction": INSTRUCTION,
        "metric": "exact cosine",
        "k": 5,
    }


def baseline():
    _, cases = read_set()
    with corpus() as (index, engine, models, actor):
        config = configuration(models)
        rows = []
        for case in cases:
            with Session(engine, info={"actor": actor}) as db:
                hits = retrieve(db, models, index.query(case))
            rows.append({"id": case["id"], "ranked": index.ranks(hits)})
        if configuration(models) != config:
            raise ValueError("Model or corpus changed")
    result = {"config": config, "rows": rows, "summary": summarize(cases, rows)}
    target = Path(".cache/dense.json")
    target.write_text(json.dumps(result, indent=2) + "\n")
    print(target, result["summary"])


if __name__ == "__main__":
    baseline()
