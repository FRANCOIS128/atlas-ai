import math
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.database import DIMENSIONS, Chunk, Document, session_for
from atlas.database import DocumentVersion as Version
from atlas.models import Ollama

router = APIRouter()
DB = Annotated[Session, Depends(session_for)]


class Query(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=800)
    top_k: int = Field(default=5, ge=1, le=10, strict=True)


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
        .where(Version.status == "indexed")
        .distinct()
    )


def index_document(db: Session, version_id: int, models: Ollama):
    version = db.get(Version, version_id, with_for_update=True)
    if version is None:
        raise HTTPException(404, "Unknown version.")
    if version.status == "indexed":
        require_same(version.model, models.identity())
        return version
    doc = db.get(Document, version.document_id, with_for_update=True)
    try:
        ident = models.identity()
        # Serialize model selection across concurrent imports, including the first two.
        db.execute(select(func.pg_advisory_xact_lock(1745971)))
        existing = db.scalars(active_models())
        for old in existing:
            require_same(old, ident)
        parts = db.scalars(
            select(Chunk).where(Chunk.version_id == version_id).order_by(Chunk.position)
        ).all()
        for start in range(0, len(parts), 16):
            batch = parts[start : start + 16]
            vectors = encode(models, [f"{version.filename}\n{c.section}\n{c.text}" for c in batch])
            for c, vector in zip(batch, vectors, strict=True):
                c.embedding = vector
        require_same(ident, models.identity())
    except HTTPException:
        # Keep source passages for retry without exposing a partially indexed document.
        for c in db.scalars(select(Chunk).where(Chunk.version_id == version_id)):
            c.embedding = None
        version.status = "failed"
        version.model = None
        db.commit()
        raise
    version.model = ident
    version.status = "indexed"
    doc.active_version_id = version_id
    db.commit()
    return version


def retrieve(db: Session, models: Ollama, query: Query) -> list[Hit]:
    indexed = set(db.scalars(active_models()))
    if not indexed:
        return []
    identity = models.identity()
    for previous in indexed:
        require_same(previous, identity)
    (vector,) = encode(
        models, ["Instruct: Retrieve passages that answer the question.\nQuery: " + query.query]
    )
    require_same(identity, models.identity())
    distance = Chunk.embedding.cosine_distance(vector)
    rows = db.execute(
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
            (1 - distance).label("score"),
        )
        .select_from(Chunk)
        .join(Version, Version.id == Chunk.version_id)
        .join(Document, Document.active_version_id == Version.id)
        .where(Version.status == "indexed", Version.model == identity, Chunk.embedding.is_not(None))
        .order_by(distance, Chunk.id)
        .limit(query.top_k)
    ).mappings()
    return [Hit.model_validate(row) for row in rows]


@router.post("/search")
def search(query: Query, request: Request, db: DB) -> list[Hit]:
    return retrieve(db, request.app.state.models, query)
