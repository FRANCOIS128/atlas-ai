import re
from hashlib import sha256

from fastapi import APIRouter, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from atlas.database import Chunk, Document
from atlas.retrieval import DB, index_document

router = APIRouter(prefix="/documents")

MAX_BYTES = 1_048_576
CHUNK_CHARS = 800
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+)$")


class DocumentInfo(BaseModel):
    id: int
    filename: str
    status: str
    model: str | None


class Passage(BaseModel):
    filename: str
    id: int
    position: int
    section: str
    line_start: int
    line_end: int
    text: str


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
    if not name.lower().endswith((".md", ".txt")):
        raise HTTPException(415, "Expected a .txt or .md file.")
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "The file exceeds 1 MiB.")
    try:
        text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise HTTPException(422, "Expected UTF-8 text.") from None
    if "\x00" in text:
        raise HTTPException(422, "NUL characters are not supported.")
    return name, sha256(raw).hexdigest(), text


@router.post("", response_model=DocumentInfo)
def ingest(file: UploadFile, request: Request, db: DB):
    name, fingerprint, text = read_file(file)
    doc_id = db.scalar(
        insert(Document)
        .values(filename=name, fingerprint=fingerprint)
        .on_conflict_do_nothing(index_elements=["filename", "fingerprint"])
        .returning(Document.id)
    )
    if doc_id is None:
        existing_id = db.scalars(
            select(Document.id).where(
                Document.filename == name, Document.fingerprint == fingerprint
            )
        ).one()
        return index_document(db, existing_id, request.app.state.models)
    count = 0
    for count, part in enumerate(split_text(text, name.lower().endswith(".md")), 1):
        if count > 4096 or len(part.section) > 1024:
            raise HTTPException(422, "Too many passages or heading path too long.")
        part.document_id = doc_id
        part.position = count
        db.add(part)
    if not count:
        raise HTTPException(422, "No non-empty passages.")
    db.commit()
    return index_document(db, doc_id, request.app.state.models)


@router.post("/{document_id}/index", response_model=DocumentInfo)
def retry(document_id: int, request: Request, db: DB):
    return index_document(db, document_id, request.app.state.models)


@router.get("", response_model=list[DocumentInfo])
def documents(db: DB):
    return db.scalars(select(Document).order_by(Document.id)).all()


@router.get("/{document_id}/chunks", response_model=list[Passage])
def passages(document_id: int, db: DB):
    if db.get(Document, document_id) is None:
        raise HTTPException(404, "Unknown document.")
    return (
        db.execute(
            select(
                Chunk.id,
                Chunk.position,
                Chunk.section,
                Chunk.line_start,
                Chunk.line_end,
                Chunk.text,
                Document.filename,
            )
            .join(Document)
            .where(Chunk.document_id == document_id)
            .order_by(Chunk.position)
        )
        .mappings()
        .all()
    )
