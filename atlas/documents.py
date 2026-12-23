import re
from hashlib import sha256
from operator import attrgetter
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy import update as sql_update
from sqlalchemy.dialects.postgresql import insert

from atlas.access import authorize, role, visible
from atlas.auth import Actor
from atlas.collections import require_collection
from atlas.database import Chunk, Document, ImportJob, PendingOriginal, Workspace
from atlas.database import DocumentVersion as Version
from atlas.extraction import extract_binary
from atlas.retrieval import DB, index_document
from atlas.storage import MAX_BYTES, StorageError
from atlas.validation import validate_payload

router = APIRouter(prefix="/documents")

CollectionFilter = Annotated[int | None, Query(ge=1, le=2147483647)]

CHUNK_CHARS = 800
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+)$")


class DocumentInfo(BaseModel):
    id: int
    version_id: int
    number: int
    ocr_pages: list[int]
    filename: str
    status: str
    model: str | None


class PendingCleanup(BaseModel):
    id: int
    filename: str


class Passage(BaseModel):
    filename: str
    id: int
    position: int
    section: str
    version_id: int
    line_start: int | None
    line_end: int | None
    page: int | None
    block: int | None
    text: str


class PassageContext(BaseModel):
    number: int
    focus_id: int
    passages: list[Passage]


def paragraphs(text: str, markdown: bool):
    headings = []
    lines = []
    for number, line in enumerate([*text.split("\n"), ""], 1):
        heading = HEADING.match(line) if markdown else None
        if not heading and line.strip():
            lines.append(line)
            continue
        if lines:
            yield number - len(lines), " / ".join(title for _, title in headings), "\n".join(lines)
            lines.clear()
        if heading:
            level = len(heading[1])
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, heading[2].strip()))


def split_text(text: str, markdown: bool):
    for start, section, paragraph in paragraphs(text, markdown):
        for offset in range(0, len(paragraph), CHUNK_CHARS):
            part = paragraph[offset : offset + CHUNK_CHARS]
            excerpt = part.strip("\n")
            if excerpt.strip():
                first = start + int(part.startswith("\n"))
                yield Chunk(
                    section=section,
                    line_start=first,
                    line_end=first + excerpt.count("\n"),
                    text=excerpt,
                )
            start += part.count("\n")


def read_file(file: UploadFile):
    name = file.filename or ""
    if not name.strip() or re.search(r"[/\\\x00-\x1f]", name) or len(name.encode()) > 255:
        raise HTTPException(400, "Use a plain filename of at most 255 bytes.")
    if not name.lower().endswith((".md", ".txt", ".pdf", ".docx")):
        raise HTTPException(415, "Expected a .txt, .md, .pdf or .docx file.")
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "The file exceeds 1 MiB.")
    validate_payload(name, raw)
    return name, raw


def parse_file(version, raw):
    suffix = version.filename.lower().rsplit(".", 1)[-1]
    if suffix in {"pdf", "docx"}:
        parts, version.ocr_pages = extract_binary(suffix, raw)
        for part in parts:
            text = part.pop("text")
            if "\x00" in text:
                raise HTTPException(422, "Invalid extracted text.")
            for offset in range(0, len(text), CHUNK_CHARS):
                piece = text[offset : offset + CHUNK_CHARS]
                if piece.strip():
                    yield Chunk(**part, text=piece)
        return
    try:
        text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise HTTPException(422, "Expected UTF-8 text.") from None
    if "\x00" in text:
        raise HTTPException(422, "NUL characters are not supported.")
    yield from split_text(text, suffix == "md")


def info(version: Version):
    return DocumentInfo(
        id=version.document_id,
        version_id=version.id,
        number=version.number,
        ocr_pages=version.ocr_pages,
        filename=version.filename,
        status=version.status,
        model=version.model,
    )


def get_document(db, document_id, *, lock=False, write=False, include_deleted=False):
    actor = db.info.get("actor")
    if actor is None:
        raise HTTPException(401, "Sign in required.")
    doc = db.get(Document, document_id, with_for_update=lock, populate_existing=True)
    if doc is None:
        raise HTTPException(404, "Unknown document.")
    # Jobs use their persisted submitter. HTTP requests also need a live session.
    if isinstance(actor, Actor):
        role(db)
    # Check visibility before write access so a hidden ID still yields a 404.
    authorize(db, doc, write=write)
    if doc.deleted and not include_deleted:
        raise HTTPException(410, "Document deleted. Its sources are unavailable.")
    return doc


def reserve(db, document_id, name, fingerprint, collection_id):
    suffix = name.lower().rsplit(".", 1)[-1]
    processor = f"{suffix}-v1"
    if document_id is None:
        collection_id = collection_id if collection_id is not None else 1
        collection = require_collection(db, collection_id)
        document_id = db.scalar(
            insert(Document)
            .values(
                workspace_id=collection.workspace_id,
                collection_id=collection_id,
                filename=name,
                fingerprint=fingerprint,
            )
            .on_conflict_do_nothing(
                index_elements=["collection_id", "filename", "fingerprint"],
                index_where=Document.deleted.is_(False),
            )
            .returning(Document.id)
        )
        if document_id is None:
            document_id = db.scalar(
                select(Document.id).where(
                    visible(db),
                    Document.collection_id == collection_id,
                    Document.filename == name,
                    Document.fingerprint == fingerprint,
                    Document.deleted.is_(False),
                )
            )
    if document_id is None:
        raise HTTPException(404, "Unknown document.")
    doc = get_document(db, document_id, lock=True, write=True)
    if collection_id is not None and doc.collection_id != collection_id:
        raise HTTPException(404, "Unknown document in this collection.")
    same_parser = Version.processor == processor
    if processor in {"md-v1", "txt-v1"}:
        # Legacy text versions share a tag. Their immutable filename records the reader.
        same_parser |= (Version.processor == "v1") & func.lower(Version.filename).endswith(
            f".{suffix}"
        )
    existing = db.scalar(
        select(Version).where(
            Version.document_id == document_id,
            Version.fingerprint == fingerprint,
            same_parser,
        )
    )
    if existing:
        return existing, False
    latest = db.scalar(select(func.max(Version.number)).where(Version.document_id == document_id))
    version = Version(
        workspace_id=doc.workspace_id,
        document_id=document_id,
        filename=name,
        fingerprint=fingerprint,
        processor=processor,
        number=(latest or 0) + 1,
    )
    db.add(version)
    db.flush()
    return version, True


def add_chunks(db, version, parts):
    count = 0
    for count, part in enumerate(parts, 1):
        if count > 4096 or len(part.section) > 1024:
            raise HTTPException(422, "Too many passages or heading path too long.")
        part.document_id = version.document_id
        part.version_id = version.id
        part.position = count
        db.add(part)
    if not count:
        raise HTTPException(422, "No non-empty passages.")


def prepare_upload(db, file, document_id, uploads, collection_id):
    role(db, write=True)
    name, raw = read_file(file)
    uploads.recover()
    fingerprint = sha256(raw).hexdigest()
    version, fresh = reserve(db, document_id, name, fingerprint, collection_id)
    return version, fresh, raw


def require_sync(db, version_id):
    job = db.scalar(select(ImportJob).where(ImportJob.version_id == version_id))
    if job and job.status != "ready":
        raise HTTPException(409, f"Use /imports/{job.id} to check or retry this import.")


def index_and_report(db, version_id, models):
    result = info(index_document(db, version_id, models))
    get_document(db, result.id, write=True)
    return result


def import_version(db, request, file, collection_id, document_id=None):
    uploads = request.app.state.uploads
    version, fresh, raw = prepare_upload(db, file, document_id, uploads, collection_id)
    require_sync(db, version.id)
    if fresh:
        add_chunks(db, version, parse_file(version, raw))
    db.flush()
    uploads.save(db, version, fresh, raw)
    vid = version.id
    db.commit()
    return index_and_report(db, vid, request.app.state.models)


@router.post("", response_model=DocumentInfo)
def ingest(file: UploadFile, request: Request, db: DB, collection_id: CollectionFilter = 1):
    return import_version(db, request, file, collection_id)


@router.post("/{document_id}/versions", response_model=DocumentInfo)
def update(
    document_id: int,
    file: UploadFile,
    request: Request,
    db: DB,
    collection_id: CollectionFilter = None,
):
    return import_version(db, request, file, collection_id, document_id)


@router.post("/{document_id}/index", response_model=DocumentInfo)
def retry(document_id: int, request: Request, db: DB):
    get_document(db, document_id, write=True)
    latest = db.scalar(
        select(Version.id)
        .where(Version.document_id == document_id)
        .order_by(Version.number.desc())
        .limit(1)
    )
    require_sync(db, latest)
    return index_and_report(db, latest, request.app.state.models)


def current_documents(db, items, *, cleanup=False, key=attrgetter("id")):
    """Recheck a whole response in one query after materializing source metadata."""
    role(db)
    if not items:
        return []
    query = select(Document.id).where(
        visible(db, write=cleanup),
        Document.id.in_([key(item) for item in items]),
        Document.deleted.is_(cleanup),
    )
    if cleanup:
        query = query.where(Document.cleanup_pending)
    allowed = set(db.scalars(query))
    return [item for item in items if key(item) in allowed]


@router.get("", response_model=list[DocumentInfo])
def documents(db: DB, collection_id: CollectionFilter = 1):
    require_collection(db, collection_id)
    newest = (
        select(Version.id)
        .where(Version.document_id == Document.id)
        .order_by(Version.number.desc())
        .limit(1)
        .correlate(Document)
        .scalar_subquery()
    )
    query = (
        select(Version)
        .select_from(Document)
        .join(Version, Version.id == func.coalesce(Document.active_version_id, newest))
        .where(visible(db), Document.collection_id == collection_id, Document.deleted.is_(False))
        .order_by(Document.id)
    )
    return current_documents(db, [info(v) for v in db.scalars(query)])


@router.get("/cleanup-pending", response_model=list[PendingCleanup])
def pending_cleanup(db: DB, collection_id: CollectionFilter = 1):
    require_collection(db, collection_id)
    rows = db.execute(
        select(Document.id, Document.filename)
        .where(
            visible(db, write=True),
            Document.collection_id == collection_id,
            Document.deleted.is_(True),
            Document.cleanup_pending.is_(True),
        )
        .order_by(Document.id)
    ).all()
    return current_documents(db, rows, cleanup=True)


@router.get("/{document_id}/versions", response_model=list[DocumentInfo])
def versions(document_id: int, db: DB):
    get_document(db, document_id)
    rows = db.scalars(
        select(Version).where(Version.document_id == document_id).order_by(Version.number)
    )
    result = [info(v) for v in rows]
    get_document(db, document_id)
    return result


def source_query(document_id):
    return (
        select(
            Chunk.id,
            Chunk.version_id,
            Chunk.position,
            Chunk.section,
            Chunk.line_start,
            Chunk.line_end,
            Chunk.page,
            Chunk.block,
            Chunk.text,
            Version.filename,
        )
        .join(Version, Version.id == Chunk.version_id)
        .where(Chunk.document_id == document_id)
    )


@router.get("/{document_id}/chunks", response_model=list[Passage])
def passages(document_id: int, db: DB):
    doc = get_document(db, document_id)
    stmt = source_query(document_id).where(Chunk.version_id == doc.active_version_id)
    rows = db.execute(stmt.order_by(Chunk.position)).mappings().all()
    get_document(db, document_id)
    return rows


@router.get("/{document_id}/versions/{version_id}/chunks/{chunk_id}", response_model=Passage)
def original(document_id: int, version_id: int, chunk_id: int, db: DB):
    get_document(db, document_id)
    row = (
        db.execute(
            source_query(document_id)
            .add_columns(Version.number)
            .where(
                Chunk.version_id == version_id,
                Chunk.id == chunk_id,
                Version.status == "indexed",
            )
        )
        .mappings()
        .one_or_none()
    )
    get_document(db, document_id)
    if row is None:
        raise HTTPException(404, "Unknown source.")
    return row


@router.get(
    "/{document_id}/versions/{version_id}/chunks/{chunk_id}/context",
    response_model=PassageContext,
)
def context(document_id: int, version_id: int, chunk_id: int, db: DB):
    focus = original(document_id, version_id, chunk_id, db)
    position = focus["position"]
    stmt = source_query(document_id).where(
        Chunk.version_id == version_id,
        Chunk.position.between(position - 2, position + 2),
    )
    if focus["page"] is not None:
        stmt = stmt.where(Chunk.page == focus["page"])
    rows = db.execute(stmt.order_by(Chunk.position)).mappings().all()
    get_document(db, document_id)
    # A concurrent deletion can remove the passages after the initial lookup.
    if not any(row["id"] == chunk_id for row in rows):
        raise HTTPException(410, "The cited passage is no longer available.")
    return {"number": focus["number"], "focus_id": chunk_id, "passages": rows}


@router.get("/{document_id}/versions/{version_id}/file", response_class=Response)
def download(document_id: int, version_id: int, request: Request, db: DB):
    get_document(db, document_id)
    version = db.get(Version, version_id)
    if version is None or version.document_id != document_id:
        raise HTTPException(404, "Unknown version.")
    # Buffer the bounded object here so revocation during the read can stop delivery.
    raw = request.app.state.storage.get(version)
    get_document(db, document_id)
    return Response(
        content=raw,
        media_type="application/octet-stream",
        headers={"Content-Disposition": "attachment", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{document_id}")
def remove_document(document_id: int, request: Request, db: DB):
    workspace = db.get(Workspace, db.info["actor"].workspace_id, with_for_update=True)
    doc = get_document(db, document_id, lock=True, write=True, include_deleted=True)
    if not doc.deleted:
        # A deleted source also invalidates any open conversation that used it.
        workspace.revision += 1
        doc.deleted, doc.cleanup_pending, doc.active_version_id = True, True, None
        versions = select(Version.id).where(Version.document_id == document_id)
        db.execute(
            sql_update(ImportJob)
            .where(ImportJob.version_id.in_(versions))
            .values(status="failed", step="deleted", retryable=False, error="Document deleted.")
        )
        db.execute(delete(Chunk).where(Chunk.document_id == document_id))
        # Make sources unavailable before any potentially failing object calls.
        db.commit()
    store = request.app.state.storage
    try:
        if doc.cleanup_pending:
            for version in db.scalars(select(Version).where(Version.document_id == document_id)):
                store.remove(version)
        # Repeated DELETE also repairs tombstones created before migration 0006.
        store.remove_remainders(document_id)
    except StorageError:
        doc.cleanup_pending = True
    else:
        db.execute(delete(PendingOriginal).where(PendingOriginal.document_id == document_id))
        doc.cleanup_pending = False
    db.commit()
    doc = get_document(db, document_id, write=True, include_deleted=True)
    return {"status": "deleted", "cleanup_pending": doc.cleanup_pending}
