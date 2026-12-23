"""Bound binary container validation before an upload reaches persistent storage."""

from copy import copy
from io import BytesIO
from time import monotonic
from urllib.parse import unquote
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile
from zlib import error as DeflateError

from fastapi import HTTPException

MAX_EXPANDED = 32 * 1024 * 1024
MAX_MEMBERS = 1024
ZIP_SECONDS = 5
PDF = b"%PDF-"
ZIP = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
OLE = bytes.fromhex("d0cf11e0a1b11ae1")


def check_member(item, seen):
    name = unquote(item.orig_filename)
    path = name.removesuffix("/").split("/")
    if any(part in ("", ".", "..") for part in path) or any(c in name for c in "\\\x00:"):
        raise HTTPException(422, "Invalid path in DOCX package.")
    if name.casefold() in seen:
        raise HTTPException(422, "Duplicate DOCX member.")
    seen.add(name.casefold())
    if item.flag_bits & 0x41 or item.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
        raise HTTPException(422, "Save the document as a standard unencrypted DOCX.")
    if path[-1].casefold() in {"vbaproject.bin", "vbadata.xml"}:
        raise HTTPException(415, "Save a macro-free DOCX.")


def check_docx(raw):
    deadline = monotonic() + ZIP_SECONDS
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if len(members) > MAX_MEMBERS or sum(m.file_size for m in members) > MAX_EXPANDED:
            raise HTTPException(413, "DOCX exceeds 1024 members or 32 MiB expanded.")
        if not {"word/document.xml", "[Content_Types].xml"}.issubset(archive.namelist()):
            raise HTTPException(422, "DOCX is missing its main document or content types.")
        seen = set()
        remaining = MAX_EXPANDED
        for item in members:
            check_member(item, seen)
            # ZipExtFile normally truncates output to the declared file size.
            # Independently measure inflation even if the directory understates it.
            bounded = copy(item)
            bounded.file_size = remaining + 65536 + 1
            size = 0
            tail = b""
            with archive.open(bounded) as source:
                while True:
                    piece = source.read(min(65536, remaining + 1))
                    if monotonic() >= deadline:
                        raise HTTPException(408, "DOCX validation timed out. Try a smaller file.")
                    if not piece:
                        break
                    size += len(piece)
                    remaining -= len(piece)
                    if remaining < 0:
                        raise HTTPException(413, "Expanded DOCX exceeds 32 MiB.")
                    if item.filename.lower().endswith((".xml", ".rels")):
                        data = tail + piece.replace(b"\x00", b"").lower()
                        if b"<!doctype" in data:
                            raise HTTPException(422, "Re-export the DOCX without a DTD.")
                        if item.filename == "[Content_Types].xml" and (
                            b"macroenabled" in data or b"vbaproject" in data
                        ):
                            raise HTTPException(415, "Save a macro-free DOCX.")
                        tail = data[-16:]
            if size != item.file_size:
                raise HTTPException(422, "DOCX member size mismatch.")


def validate_payload(name: str, raw: bytes) -> None:
    suffix = name.lower().rsplit(".", 1)[-1]
    if suffix in ("txt", "md") and not raw.startswith((PDF, OLE, *ZIP)):
        return
    if suffix == "pdf" and raw.startswith(PDF):
        if not raw.rstrip().endswith(b"%%EOF"):
            raise HTTPException(422, "Incomplete PDF. Export the document again.")
        return
    if suffix == "docx" and raw.startswith(ZIP):
        try:
            check_docx(raw)
        except (BadZipFile, DeflateError, EOFError, ValueError, NotImplementedError):
            raise HTTPException(422, "Corrupt DOCX. Save the document again.") from None
        return
    raise HTTPException(415, "Expected a matching TXT, Markdown, PDF or DOCX file.")
