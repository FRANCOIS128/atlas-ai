"""Smoke test the selected default and optional strategies with live, local models."""

import json
from pathlib import Path
from uuid import uuid4

from scripts.demo import COMPARE, MANUALS, api, check_claims, upload
from scripts.local_models import local_models
from scripts.sandbox import isolated_database


def verify(result, hits, strategy):
    info = result["retrieval"]
    assert info["used"] == strategy and not info["degraded"], info
    check_claims(result, {"Finch": 20, "Heron": 90})
    for citation in result["citations"]:
        hit = hits[citation["source_id"] - 1]
        assert all(
            hit[field] == citation[field]
            for field in ("version_id", "document_id", "chunk_id", "line_start", "line_end")
        )
        lines = MANUALS[Path(hit["filename"]).stem].splitlines()
        source = "\n".join(lines[hit["line_start"] - 1 : hit["line_end"]])
        assert source == hit["text"] == citation["excerpt"]
        print(strategy, hit["filename"], hit["line_start"], source)


def main():
    with isolated_database() as settings, local_models(settings), api(settings) as client:
        upload(client, MANUALS)
        rankings = {}
        for strategy in ("dense", "keyword", "rrf", "rerank"):
            options = {} if strategy == "dense" else {"strategy": strategy}
            search = client.post("/search", json={"query": COMPARE, **options}).raise_for_status()
            assert search.headers["x-atlas-retrieval"] == strategy
            assert "x-atlas-degraded" not in search.headers
            hits = search.json()
            assert {hit["filename"] for hit in hits} == {"finch.md", "heron.md"}
            rankings[strategy] = hits
            print(strategy, [(h["filename"], h["line_start"]) for h in hits])
        answer = client.post("/ask", json={"question": COMPARE}).raise_for_status().json()
        verify(answer, rankings["dense"], "dense")

        root = "/collections/1/conversations"
        thread = client.post(root, json={"title": "Recorder comparison"}).raise_for_status()
        path = f"{root}/{thread.json()['id']}"
        body = {"request_id": str(uuid4()), "question": COMPARE, "strategy": "rerank"}
        response = client.post(path + "/stream", json=body).raise_for_status()
        final = json.loads(response.text.strip().split("data: ")[-1])
        assert final["type"] == "complete", final["message"]["status"]
        verify(final["message"], rankings["rerank"], "rerank")
        assert client.get(path + "/messages").json() == [final["message"]]


if __name__ == "__main__":
    main()
