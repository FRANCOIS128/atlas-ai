"""Observe rows at the SQL boundary and the complete inputs to both model stages."""

import json
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from atlas import rerank, retrieval

SECRET = "PRIVATE_PINE_842"
OTHER = "PRIVATE_ELM_739"
PUBLIC = "ZX-17 allows 24 clips."


def restrict(owner, doc):
    owner.post(
        f"/documents/{doc}/permissions", json={"restricted": True, "grants": []}
    ).raise_for_status()


def test_candidates_before_limit_and_before_model_inputs(team, monkeypatch):
    owner, client = team.owner, team.viewer

    def embed(texts):
        return [[0.7, 0.3] + [0.0] * 1022 if PUBLIC in t else [1.0] + [0.0] * 1023 for t in texts]

    monkeypatch.setattr(owner.app.state.models, "embed", embed)
    private = "\n\n".join(f"ZX-17 thermal {SECRET} {i}" for i in range(12))
    hidden = (
        owner.post("/documents", files={"file": ("a.txt", private)}).raise_for_status().json()["id"]
    )
    allowed = (
        owner.post("/documents", files={"file": ("z.txt", PUBLIC)}).raise_for_status().json()["id"]
    )
    owner.post(
        f"/documents?collection_id={team.other_collection}",
        headers=team.header,
        files={"file": ("a.txt", "ZX-17 thermal " + OTHER)},
    ).raise_for_status()
    query = {"query": "ZX-17 thermal", "top_k": 1}
    assert owner.post("/search", json=query).json()[0]["document_id"] == hidden
    restrict(owner, hidden)

    sql_rows, reranker_inputs, model_inputs = [], [], []
    original = retrieval.ordered

    def ordered(*args):
        hits = original(*args)
        sql_rows.append([h.document_id for h in hits])
        return hits

    def logits(query, passages):
        reranker_inputs.append(passages)
        return [1.0] * len(passages)

    def generate(messages, schema):
        model_inputs.append(json.dumps(messages))
        return json.dumps({"claims": [{"source_id": 1, "claim": PUBLIC, "quote": PUBLIC}]})

    monkeypatch.setattr(retrieval, "ordered", ordered)
    monkeypatch.setattr(rerank, "logits", logits)
    monkeypatch.setattr(client.app.state.models, "generate", generate, raising=False)
    root = "/collections/1/conversations"
    thread = client.post(root, json={"title": "Checks"}).raise_for_status().json()["id"]
    for strategy in ("dense", "keyword", "rrf", "rerank"):
        q = {**query, "strategy": strategy}
        result = client.post("/search", json=q).raise_for_status()
        assert result.headers["x-atlas-retrieval"] == strategy
        assert [h["document_id"] for h in result.json()] == [allowed]
        question = {"question": query["query"], "strategy": strategy, "top_k": 1}
        response = client.post("/ask", json=question).raise_for_status().json()
        stream = client.post(
            f"{root}/{thread}/stream", json={**question, "request_id": str(uuid4())}
        ).raise_for_status()
        for answer in (response, json.loads(stream.text.strip().split("data: ")[-1])["message"]):
            assert answer["status"] == "answered"
            assert [c["document_id"] for c in answer["citations"]] == [allowed]
        assert client.post("/search", json={**q, "document_ids": [hidden]}).json() == []
        assert (
            client.post("/ask", json={**question, "document_ids": [hidden]}).json()["status"]
            == "empty_library"
        )
        assert (
            client.post("/search", json={**q, "collection_id": team.other_collection}).status_code
            == 404
        )
    assert sql_rows and all(row in ([], [allowed]) for row in sql_rows)
    assert len(reranker_inputs) == 3 and all(
        len(items) == 1 and PUBLIC in items[0] and SECRET not in items[0] and OTHER not in items[0]
        for items in reranker_inputs
    )
    assert len(model_inputs) == 8
    assert all(PUBLIC in m and SECRET not in m and OTHER not in m for m in model_inputs)


def test_no_implicit_identity_in_direct_retrieval(engine):
    with Session(engine) as db, pytest.raises(HTTPException) as error:
        retrieval.retrieve(db, None, retrieval.Query(query="ZX-17"), strategy="keyword")
    assert error.value.status_code == 401


def test_revoke_after_candidate_queries_prevents_reranker_dispatch(team, monkeypatch):
    doc = (
        team.owner.post("/documents", files={"file": ("manual.txt", PUBLIC)})
        .raise_for_status()
        .json()
    )
    original = retrieval.keyword
    observed = []

    def revoke(*args):
        results = original(*args)
        assert results
        restrict(team.owner, doc["id"])
        return results

    monkeypatch.setattr(retrieval, "keyword", revoke)
    monkeypatch.setattr(rerank, "logits", lambda *args: observed.append(True))
    response = team.viewer.post("/search", json={"query": "ZX-17", "strategy": "rerank"})
    assert response.status_code == 409
    assert observed == [] and PUBLIC not in response.text
