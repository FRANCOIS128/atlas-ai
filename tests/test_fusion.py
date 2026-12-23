import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from atlas import retrieval
from atlas.retrieval import Hit, Query, Trace, fuse, retrieve
from scripts.sandbox import retrieval_actor


def candidate(n):
    return Hit(
        chunk_id=n,
        document_id=n,
        version_id=n,
        filename=f"{n}.txt",
        section="",
        line_start=1,
        line_end=1,
        page=None,
        block=None,
        text="abc",
        score=100 - n,
    )


def test_reciprocal_ranks_ignore_raw_scores_and_repeated_entries():
    a, b, c, d = map(candidate, range(1, 5))
    result = fuse([a, b, c], [c, b, d, d])
    assert [h.chunk_id for h in result] == [3, 2, 1, 4]
    assert [h.score for h in result] == [1 / 63 + 1 / 61, 2 / 62, 1 / 61, 1 / 63]
    assert c.score == 97
    assert fuse([], []) == []
    assert fuse([a], [])[0].score == 1 / 61
    assert len(fuse([a], [a.model_copy(update={"version_id": 7})])) == 2
    assert [h.chunk_id for h in fuse([b, a], [a, b])] == [1, 2]


def test_pool_and_zero_keyword_coverage(client, engine):
    client.post(
        "/documents", files={"file": ("facts.txt", "\n\n".join(f"term {i}" for i in range(22)))}
    ).raise_for_status()
    with Session(engine, info={"actor": retrieval_actor(client)}) as db:
        t = Trace()
        hits = retrieve(
            db, client.app.state.models, Query(query="missing", top_k=3), strategy="rrf", trace=t
        )
        assert len(hits) == 3
        assert t.counts["dense"] == 10 and t.counts["keyword"] == 0
        assert [h.score for h in hits] == [1 / 61, 1 / 62, 1 / 63]
        assert (
            retrieve(
                db, client.app.state.models, Query(query="term", document_ids=[]), strategy="rrf"
            )
            == []
        )


def test_switch_between_lists_rejects_stale_fusion(client, engine, monkeypatch):
    doc = client.post("/documents", files={"file": ("race.txt", "term 1")}).json()
    keyword = retrieval.keyword

    def publish(*args):
        client.post(
            f"/documents/{doc['id']}/versions", files={"file": ("race.txt", "term 2")}
        ).raise_for_status()
        return keyword(*args)

    monkeypatch.setattr(retrieval, "keyword", publish)
    with (
        Session(engine, info={"actor": retrieval_actor(client)}) as db,
        pytest.raises(HTTPException) as error,
    ):
        retrieve(db, client.app.state.models, Query(query="term"), strategy="rrf")
    assert error.value.detail == "source_changed"


def test_broken_embedding_is_not_treated_as_empty(client, engine, monkeypatch):
    client.post("/documents", files={"file": ("item.txt", "term")}).raise_for_status()
    monkeypatch.setattr(client.app.state.models, "embed", lambda _: [])
    with (
        Session(engine, info={"actor": retrieval_actor(client)}) as db,
        pytest.raises(HTTPException) as error,
    ):
        retrieve(db, client.app.state.models, Query(query="term"), strategy="rrf")
    assert error.value.status_code == 502
