import math

import pytest
from sqlalchemy.orm import Session

from atlas import rerank
from atlas.retrieval import Query, Trace, retrieve
from scripts.sandbox import retrieval_actor


def ranked(client, engine, strategy):
    with Session(engine, info={"actor": retrieval_actor(client)}) as db:
        trace = Trace()
        hits = retrieve(
            db,
            client.app.state.models,
            Query(query="term", top_k=5),
            strategy=strategy,
            trace=trace,
        )
        return hits, trace


@pytest.fixture
def library(client):
    text = "\n\n".join(f"term {i}" for i in range(18))
    client.post("/documents", files={"file": ("pool.txt", text)}).raise_for_status()


def test_only_rerank_fixed_pool(library, client, engine, monkeypatch):
    def logits(query, passages):
        assert query == "term" and len(passages) == 10
        return list(range(10))

    monkeypatch.setattr(rerank, "logits", logits)
    hits, t = ranked(client, engine, "rerank")
    assert [h.text for h in hits] == [f"term {i}" for i in range(9, 4, -1)]
    assert not t.degraded and t.counts["pairs"] == 10


@pytest.mark.parametrize("scores", [[math.nan] * 10, [1.0]])
def test_bad_predictions_preserve_fusion(library, client, engine, monkeypatch, scores):
    monkeypatch.setattr(rerank, "logits", lambda *_: scores)
    hits, t = ranked(client, engine, "rerank")
    assert hits == ranked(client, engine, "rrf")[0]
    assert t.degraded == "invalid_scores"


def test_missing_files_restore_fusion(library, client, engine, tmp_path, monkeypatch):
    monkeypatch.setattr(rerank, "DIRECTORY", tmp_path)
    hits, t = ranked(client, engine, "rerank")
    assert t.degraded == "model_unavailable"
    assert hits == ranked(client, engine, "rrf")[0]
    assert not list(tmp_path.iterdir())


def test_bad_digest_prevents_loading(tmp_path):
    (tmp_path / "tokenizer.json").write_bytes(b"damaged")
    with pytest.raises(ValueError, match="digest"):
        rerank.load(tmp_path)


def test_failed_native_provider_is_visible(library, client, engine, monkeypatch):
    def failure(*args):
        raise RuntimeError("Provider offline")

    monkeypatch.setattr(rerank, "logits", failure)
    hits, trace = ranked(client, engine, "rerank")
    assert hits == ranked(client, engine, "rrf")[0]
    assert trace.degraded == "reranker_error"
