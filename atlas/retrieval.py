import math
from contextlib import contextmanager
from dataclasses import dataclass, field
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas import rerank
from atlas.access import authorize, role, visible
from atlas.auth import Actor, session_query
from atlas.collections import require_collection
from atlas.config import Strategy
from atlas.database import DIMENSIONS, Chunk, Document, Workspace, session_for
from atlas.database import DocumentVersion as Version
from atlas.lexical import lexical_score
from atlas.models import Ollama

router = APIRouter()
DB = Annotated[Session, Depends(session_for)]


RRF_C = 60
DEPTH = 10

DocumentId = Annotated[int, Field(ge=1, le=2147483647, strict=True)]
INSTRUCTION = "Instruct: Retrieve passages that answer the question.\nQuery: "


class Options(BaseModel):
    strategy: Strategy | None = None
    document_ids: list[DocumentId] | None = Field(default=None, max_length=256)
    top_k: int = Field(default=5, ge=1, le=10, strict=True)

    def options(self):
        return Options.model_validate(self.model_dump()).model_dump()


class Query(Options):
    model_config = ConfigDict(str_strip_whitespace=True)
    collection_id: int = Field(default=1, ge=1, le=2147483647, strict=True)
    query: str = Field(min_length=1, max_length=800, pattern=r"^[^\x00]+$")


class RetrievalInfo(BaseModel):
    options: Options
    used: Strategy | None = None
    degraded: str | None = None

    def headers(self):
        headers = {"X-Atlas-Retrieval": self.used} if self.used else {}
        if self.degraded:
            headers["X-Atlas-Degraded"] = self.degraded
        return headers


class Hit(BaseModel):
    chunk_id: int
    document_id: int
    filename: str
    section: str
    version_id: int
    line_start: int | None
    line_end: int | None
    page: int | None
    block: int | None
    text: str
    score: float
    fingerprint: str = Field(default="", exclude=True)
    position: int = Field(default=0, exclude=True)

    def tie(self):
        return self.filename, self.fingerprint, self.position, self.chunk_id


@dataclass
class Trace:
    degraded: str | None = None
    ms: dict[str, float] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)

    @contextmanager
    def measure(self, stage):
        start = perf_counter()
        try:
            yield
        finally:
            self.ms[stage] = (perf_counter() - start) * 1000


def encode(models: Ollama, texts: list[str]):
    vectors = models.embed(texts)
    if (
        not isinstance(vectors, list)
        or len(vectors) != len(texts)
        or any(
            not isinstance(v, list)
            or len(v) != DIMENSIONS
            or not all(type(x) in (int, float) and abs(x) < 1e10 and math.isfinite(x) for x in v)
            or not 1e-12 < math.hypot(*v) < 1e10
            for v in vectors
        )
    ):
        raise HTTPException(502, f"Expected nonzero, finite {DIMENSIONS}-dimensional embeddings.")
    return vectors


def require_same(model, current):
    if model != current:
        raise HTTPException(
            409, "Embedding model mismatch. Use the original model or a fresh database."
        )


def active_models():
    return (
        select(Version.model)
        .join(Document, Document.active_version_id == Version.id)
        .where(Version.status == "indexed", Document.deleted.is_(False))
        .distinct()
    )


def check_index_access(db, doc, *, publishing=False):
    actor = db.info["actor"]
    if isinstance(actor, Actor):
        query = session_query(actor)
        if not db.scalar(query.with_for_update(read=True) if publishing else query):
            raise HTTPException(401, "Session ended.")
    authorize(db, doc, write=True)
    if doc.deleted:
        raise HTTPException(410, "Document deleted.")


def lock_source(db, document_id, version_id):
    doc = db.get(Document, document_id, with_for_update=True, populate_existing=True)
    if doc.deleted:
        raise HTTPException(410, "Document deleted.")
    version = db.get(Version, version_id, with_for_update=True, populate_existing=True)
    return doc, version


def index_document(db: Session, version_id: int, models: Ollama, *, commit=True):
    version = db.get(Version, version_id)
    if version is None:
        raise HTTPException(404, "Unknown version.")
    doc_id = version.document_id
    check_index_access(db, db.get(Document, doc_id))
    if version.status == "indexed":
        require_same(version.model, models.identity())
        check_index_access(db, db.get(Document, doc_id, populate_existing=True))
        return version
    source = select(Chunk).where(Chunk.version_id == version_id).order_by(Chunk.position)
    inputs = [
        (part.id, f"{version.filename}\n{part.section}\n{part.text}") for part in db.scalars(source)
    ]
    if not inputs:
        raise HTTPException(409, "No extracted passages. Retry the original import.")
    # Release the read transaction while the model is working. Do not block newer uploads.
    db.commit()
    try:
        ident = models.identity()
        vectors = []
        for start in range(0, len(inputs), 16):
            check_index_access(db, db.get(Document, doc_id, populate_existing=True))
            db.commit()
            vectors.extend(encode(models, [text for _, text in inputs[start : start + 16]]))
        require_same(ident, models.identity())
        # Serialize publication with role and grant changes in the same lock order.
        db.get(Workspace, db.info["actor"].workspace_id, with_for_update={"read": True})
        doc, version = lock_source(db, doc_id, version_id)
        check_index_access(db, doc, publishing=True)
        if version.status == "indexed":
            require_same(version.model, ident)
            return version
        db.execute(select(func.pg_advisory_xact_lock(1745971)))
        for current in db.scalars(
            active_models().where(Document.collection_id == doc.collection_id)
        ):
            require_same(current, ident)
        parts = db.scalars(source).all()
        if [c.id for c in parts] != [i for i, _ in inputs]:
            raise HTTPException(409, "Source changed during embedding.")
        for part, vector in zip(parts, vectors, strict=True):
            part.embedding = vector
        version.model = ident
        version.status = "indexed"
        latest = db.scalar(select(func.max(Version.number)).where(Version.document_id == doc_id))
        if latest == version.number:
            doc.active_version_id = version_id
        if commit:
            db.commit()
        return version
    except HTTPException:
        db.rollback()
        _, version = lock_source(db, doc_id, version_id)
        if version.status != "indexed":
            version.status = "failed"
            version.model = None
            db.commit()
        raise


def scope(db, query):
    condition = (
        (Document.collection_id == query.collection_id)
        & visible(db)
        & session_query(db.info["actor"]).exists()
    )
    if query.document_ids is not None:
        condition &= Document.id.in_(query.document_ids)
    return condition


def candidates(db, query, score):
    return (
        select(
            Chunk.id.label("chunk_id"),
            Chunk.document_id,
            Version.filename,
            Chunk.version_id,
            Chunk.page,
            Chunk.block,
            Chunk.section,
            Chunk.line_start,
            Chunk.line_end,
            Chunk.text,
            Version.fingerprint,
            Chunk.position,
            score.label("score"),
        )
        .select_from(Chunk)
        .join(Version, Version.id == Chunk.version_id)
        .join(Document, Document.active_version_id == Version.id)
        .where(
            Version.status == "indexed",
            scope(db, query),
            Document.deleted.is_(False),
            Chunk.embedding.is_not(None),
        )
    )


def ordered(db, statement, order, limit):
    rows = db.execute(
        statement.order_by(
            order, Version.filename.collate("C"), Version.fingerprint, Chunk.position, Chunk.id
        ).limit(limit)
    ).mappings()
    return [Hit.model_validate(row) for row in rows]


def dense(db, models, query, limit, trace):
    with trace.measure("catalog"):
        indexed = set(db.scalars(active_models().where(scope(db, query))))
    if not indexed:
        return []
    with trace.measure("embed"):
        identity = models.identity()
        for previous in indexed:
            require_same(previous, identity)
        (vector,) = encode(models, [INSTRUCTION + query.query])
        require_same(identity, models.identity())
    with trace.measure("dense_sql"):
        distance = Chunk.embedding.cosine_distance(vector)
        statement = candidates(db, query, 1 - distance).where(Version.model == identity)
        return ordered(db, statement, distance, limit)


def keyword(db, query, limit, trace):
    with trace.measure("keyword_sql"):
        score = lexical_score(query.query)
        if score is None:
            return []
        statement = candidates(db, query, score).where(score > 0)
        return ordered(db, statement, score.desc(), limit)


def fuse(*rankings: list[Hit]) -> list[Hit]:
    candidates_by_key = {}
    totals = {}
    for hits in rankings:
        seen = set()
        for rank, hit in enumerate(hits, 1):
            key = hit.version_id, hit.chunk_id
            if key in seen:
                continue
            seen.add(key)
            candidates_by_key[key] = hit
            totals[key] = totals.get(key, 0.0) + 1 / (RRF_C + rank)
    ordered_keys = sorted(totals, key=lambda k: (-totals[k], candidates_by_key[k].tie()))
    return [candidates_by_key[k].model_copy(update={"score": totals[k]}) for k in ordered_keys]


def verify_active(db, query, hits, *, lock=True):
    role(db)
    expected = {(h.document_id, h.version_id) for h in hits}
    if not expected:
        return
    stmt = (
        select(Document.id, Document.active_version_id)
        .where(
            scope(db, query),
            Document.id.in_({doc for doc, _ in expected}),
            Document.deleted.is_(False),
        )
        .order_by(Document.id)
    )
    current = db.execute(stmt.with_for_update(read=True) if lock else stmt)
    if set(current) != expected:
        raise HTTPException(409, "source_changed")


def hybrid(db, models, query, depth, trace):
    semantic = dense(db, models, query, depth, trace)
    lexical = keyword(db, query, depth, trace)
    with trace.measure("fusion"):
        pool = fuse(semantic, lexical)
        trace.counts.update(dense=len(semantic), keyword=len(lexical), union=len(pool))
        return pool


def retrieve(
    db: Session,
    models: Ollama,
    query: Query,
    *,
    strategy="dense",
    depth=DEPTH,
    trace: Trace | None = None,
) -> list[Hit]:
    role(db)
    require_collection(db, query.collection_id)
    trace = trace or Trace()
    if strategy == "dense":
        hits = dense(db, models, query, query.top_k, trace)
    elif strategy == "keyword":
        hits = keyword(db, query, query.top_k, trace)
    elif strategy in ("rrf", "rerank"):
        pool = hybrid(db, models, query, depth, trace)
        ranked = pool
        if strategy == "rerank":
            verify_active(db, query, pool, lock=False)
            with trace.measure("rerank"):
                ranked = rerank.reorder(query.query, pool[: rerank.POOL], trace)
        # Catch publications between lists or during inference without holding a row lock.
        with trace.measure("validate"):
            verify_active(db, query, pool)
        hits = ranked[: query.top_k]
    else:
        raise ValueError("Unknown retrieval strategy")
    if strategy in ("dense", "keyword"):
        verify_active(db, query, hits, lock=False)
    trace.counts[strategy] = len(hits)
    return hits


def selected(db, state, query):
    settings = state.settings
    requested = query.strategy or settings.retrieval_strategy
    strategy = "dense" if settings.force_dense else requested
    trace = Trace()
    hits = retrieve(db, state.models, query, strategy=strategy, trace=trace)
    info = RetrievalInfo(
        options=query.options(),
        used="rrf" if trace.degraded else strategy,
        degraded="forced_dense" if requested != strategy else trace.degraded,
    )
    return hits, info


@router.post("/search")
def search(query: Query, request: Request, db: DB, response: Response) -> list[Hit]:
    hits, info = selected(db, request.app.state, query)
    response.headers.update(info.headers())
    return hits
