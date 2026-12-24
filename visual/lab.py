"""Optional sandbox-only synchronous PDF ingestion. Never registered in atlas.main."""

import sys
from hashlib import sha256
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from atlas.access import role, visible
from atlas.auth import Actor, library_access, require_session
from atlas.collections import require_collection
from atlas.database import Document, DocumentVersion
from atlas.documents import add_chunks, get_document, info, read_file, retry
from atlas.main import create_app
from atlas.retrieval import DB, index_document
from visual import ocr, preview
from visual.corpus import manifest
from visual.run import execute

router = APIRouter(prefix="/visual", dependencies=[Depends(library_access)])
PROCESSOR = "pdf-vision3-v1"


def require_owner(db):
    if role(db) != "owner":
        raise HTTPException(403, "Workspace owner required.")


def publish(db, version_id, models):
    require_owner(db)
    # The indexer holds the workspace lock until commit. Recheck the owner's
    # role after embedding so a downgrade cannot publish a pending version.
    result = info(index_document(db, version_id, models, commit=False))
    require_owner(db)
    get_document(db, result.id, write=True)
    db.commit()
    return result


@router.post("/import")
def ingest(file: UploadFile, request: Request, db: DB, document_id: int | None = None):
    state = request.app.state
    if not state.settings.db_name.startswith("atlas_test_"):
        raise HTTPException(403, "Use an isolated test database.")
    require_owner(db)
    library = require_collection(db, 1)
    name, raw = read_file(file)
    fingerprint = sha256(raw).hexdigest()
    if manifest()["files"].get(name) != fingerprint:
        raise HTTPException(422, "Only the four original experiment PDFs are accepted.")
    state.uploads.recover()
    if document_id is None:
        db.execute(
            insert(Document)
            .values(
                workspace_id=library.workspace_id,
                collection_id=1,
                filename=name,
                fingerprint=fingerprint,
            )
            .on_conflict_do_nothing()
        )
        document_id = db.scalar(
            select(Document.id).where(
                visible(db, write=True),
                Document.collection_id == 1,
                Document.filename == name,
                Document.fingerprint == fingerprint,
                Document.deleted.is_(False),
            )
        )
    if document_id is None:
        raise HTTPException(404, "Unknown document.")
    doc = get_document(db, document_id, lock=True, write=True)
    if doc.collection_id != 1:
        raise HTTPException(404, "Unknown document.")
    prior = db.scalar(
        select(DocumentVersion.id).where(
            DocumentVersion.document_id == doc.id,
            DocumentVersion.fingerprint == fingerprint,
            DocumentVersion.processor == PROCESSOR,
        )
    )
    if prior is not None:
        return publish(db, prior, state.models)
    latest = db.scalar(
        select(func.max(DocumentVersion.number)).where(DocumentVersion.document_id == doc.id)
    )
    version = DocumentVersion(
        document_id=doc.id,
        workspace_id=doc.workspace_id,
        filename=name,
        fingerprint=fingerprint,
        number=(latest or 0) + 1,
        processor=PROCESSOR,
    )
    db.add(version)
    db.flush()
    try:
        add_chunks(db, version, ocr.extract(version, raw))
    except (TimeoutError, OSError):
        raise HTTPException(
            503, "Local OCR unavailable. Retry or use a separate text-only run."
        ) from None
    except ValueError:
        raise HTTPException(422, "Unusable page region. Use the native reader.") from None
    require_owner(db)
    get_document(db, version.document_id, write=True)
    db.flush()
    state.uploads.save(db, version, True, raw)
    vid = version.id
    db.commit()
    return publish(db, vid, state.models)


def lab_access(request: Request, actor: Annotated[Actor, Depends(require_session)]):
    library_access(request, actor)
    # The generic retry publishes the newest pending version without checking
    # its processor. In this disposable app, retry through the guarded importer.
    if request.scope["endpoint"] is retry:
        raise HTTPException(409, "Retry the original experiment PDF through /visual/import.")


def create_lab(settings):
    if not settings.db_name.startswith("atlas_test_"):
        raise ValueError("The visual experiment requires a disposable database")
    app = create_app(settings)
    app.dependency_overrides[library_access] = lab_access
    app.include_router(router)
    app.include_router(preview.router)
    return app


if __name__ == "__main__":
    execute(Path(sys.argv[1]), "ocr", "/visual/import", create_lab)
