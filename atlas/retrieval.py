import math
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.collections import require_collection
from atlas.database import DIMENSIONS, Chunk, Document, session_for
from atlas.database import DocumentVersion as Version
from atlas.models import Ollama

router = APIRouter()
DB = Annotated[Session, Depends(session_for)]


class Query(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    collection_id: int = Field(default=1, ge=1, le=2147483647, strict=True)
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
        .where(Version.status == "indexed", Document.deleted.is_(False))
        .distinct()
    )


def lock_source(db, document_id, version_id):
    doc = db.get(Document, document_id, with_for_update=True, populate_existing=True)
    if doc.deleted:
        raise HTTPException(410, "Document deleted.")
    version = db.get(Version, version_id, with_for_update=True, populate_existing=True)
    return doc, version


def index_document(db: Session, version_id: int, models: Ollama):
    version = db.get(Version, version_id)
    if version is None:
        raise HTTPException(404, "Unknown version.")
    doc_id = version.document_id
    if db.get(Document, doc_id).deleted:
        raise HTTPException(410, "Document deleted.")
    if version.status == "indexed":
        require_same(version.model, models.identity())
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
            vectors.extend(encode(models, [text for _, text in inputs[start : start + 16]]))
        require_same(ident, models.identity())
        doc, version = lock_source(db, doc_id, version_id)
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


def retrieve(db: Session, models: Ollama, query: Query) -> list[Hit]:
    require_collection(db, query.collection_id)
    scope = Document.collection_id == query.collection_id
    indexed = set(db.scalars(active_models().where(scope)))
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
        .where(
            Version.status == "indexed",
            scope,
            Version.model == identity,
            Document.deleted.is_(False),
            Chunk.embedding.is_not(None),
        )
        .order_by(distance, Chunk.id)
        .limit(query.top_k)
    ).mappings()
    return [Hit.model_validate(row) for row in rows]


@router.post("/search")
def search(query: Query, request: Request, db: DB) -> list[Hit]:
    return retrieve(db, request.app.state.models, query)
