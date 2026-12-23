"""Recoverable, version-scoped imports with ID-only broker messages."""

from dataclasses import dataclass
from operator import attrgetter

from fastapi import APIRouter, HTTPException, Request, UploadFile
from kombu.exceptions import OperationalError
from pydantic import BaseModel
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.access import visible
from atlas.collections import require_collection
from atlas.database import Chunk, Document, DocumentVersion, ImportJob, Workspace, engine_for
from atlas.documents import (
    CollectionFilter,
    add_chunks,
    current_documents,
    get_document,
    parse_file,
    prepare_upload,
)
from atlas.models import Ollama
from atlas.retrieval import DB, index_document
from atlas.storage import ObjectStore, StorageError
from atlas.worker import application

router = APIRouter(prefix="/imports")
LOCK_NAMESPACE = 18642


@dataclass(frozen=True)
class JobActor:
    """An import runs under the submitter's live grants, independently of login lifetime."""

    user_id: int
    workspace_id: int


class Progress(BaseModel):
    id: int
    document_id: int
    version_id: int
    status: str
    step: str
    attempts: int
    chunk_count: int
    retryable: bool
    error: str | None
    ocr_pages: list[int]


class ListedImport(Progress):
    filename: str
    number: int


def lock_writable_document(db, doc_id):
    db.get(Workspace, db.info["actor"].workspace_id, with_for_update={"read": True})
    return get_document(db, doc_id, lock=True, write=True)


def get_job(db, job_id, *, write=False):
    job = db.get(ImportJob, job_id)
    if job is None or job.workspace_id != db.info["actor"].workspace_id:
        raise HTTPException(404, "Unknown import.")
    doc_id = db.get(DocumentVersion, job.version_id).document_id
    if write:
        lock_writable_document(db, doc_id)
    else:
        get_document(db, doc_id)
    return job


def count_chunks(db, version_id):
    return db.scalar(select(func.count(Chunk.id)).where(Chunk.version_id == version_id))


def progress(db, job):
    version = db.get(DocumentVersion, job.version_id)
    result = summarize(job, version, count_chunks(db, version.id))
    get_document(db, version.document_id)
    return result


def summarize(job, version, chunk_count):
    return Progress(
        id=job.id,
        document_id=version.document_id,
        version_id=version.id,
        status=job.status,
        step=job.step,
        attempts=job.attempts,
        chunk_count=chunk_count,
        retryable=job.retryable,
        error=job.error,
        ocr_pages=version.ocr_pages,
    )


def publish(settings, job_id, delay=0):
    with application(settings) as celery:
        celery.send_task(
            "atlas.import_version",
            args=[job_id],
            queue=settings.db_name,
            countdown=delay,
            retry=False,
        )


def dispatch(db, settings, job_id, delay=0):
    # Make the database checkpoint visible before a fast worker consumes the message.
    db.commit()
    try:
        publish(settings, job_id, delay)
    except (OperationalError, RedisError, OSError):
        job = db.get(ImportJob, job_id, with_for_update=True)
        if job.status == "queued":
            job.status = "failed"
            job.step = "dispatch"
            job.error = "Broker unavailable. Start Redis and retry this import."
            job.retryable = True
            db.commit()


@router.post("", response_model=Progress, status_code=202)
def submit(
    file: UploadFile,
    request: Request,
    db: DB,
    document_id: int | None = None,
    collection_id: CollectionFilter = None,
):
    uploads = request.app.state.uploads
    version, fresh, raw = prepare_upload(db, file, document_id, uploads, collection_id)
    job = db.scalar(select(ImportJob).where(ImportJob.version_id == version.id))
    if job is not None:
        return progress(db, job)
    uploads.save(db, version, fresh, raw)
    job = ImportJob(
        version_id=version.id, workspace_id=version.workspace_id, actor_id=db.info["actor"].user_id
    )
    db.add(job)
    if not fresh and version.status == "indexed":
        job.status, job.step, job.retryable = "ready", "complete", False
        db.commit()
    else:
        db.flush()
        dispatch(db, request.app.state.settings, job.id)
    return progress(db, job)


@router.get("", response_model=list[ListedImport])
def list_imports(db: DB, collection_id: CollectionFilter = 1):
    require_collection(db, collection_id)
    # Select the latest version before joining jobs. A synchronous update may have no job.
    latest = (
        select(DocumentVersion.id)
        .where(DocumentVersion.document_id == Document.id)
        .order_by(DocumentVersion.number.desc())
        .limit(1)
        .correlate(Document)
        .scalar_subquery()
    )
    counts = select(func.count(Chunk.id)).where(Chunk.version_id == DocumentVersion.id)
    rows = db.execute(
        select(ImportJob, DocumentVersion, counts.scalar_subquery())
        .select_from(Document)
        .join(DocumentVersion, DocumentVersion.id == latest)
        .join(ImportJob, ImportJob.version_id == DocumentVersion.id)
        .where(visible(db), Document.collection_id == collection_id, Document.deleted.is_(False))
        .order_by(Document.id)
    )
    results = [
        ListedImport(
            **summarize(job, version, count).model_dump(),
            filename=version.filename,
            number=version.number,
        )
        for job, version, count in rows
    ]
    return current_documents(db, results, key=attrgetter("document_id"))


@router.get("/{job_id}", response_model=Progress)
def read_job(job_id: int, db: DB):
    return progress(db, get_job(db, job_id))


def claim(conn, job_id):
    return conn.scalar(select(func.pg_try_advisory_xact_lock(LOCK_NAMESPACE, job_id)))


@router.post("/{job_id}/retry", response_model=Progress)
def retry(job_id: int, request: Request, db: DB):
    job = get_job(db, job_id, write=True)
    acquired = claim(db, job_id)
    db.refresh(job)
    if not acquired or job.status == "ready":
        return progress(db, job)
    if not job.retryable:
        raise HTTPException(409, "Correct the document and upload a new version.")
    if job.status == "failed":
        job.actor_id = db.info["actor"].user_id
    job.failures = 0
    job.status, job.step, job.error = "queued", "waiting", None
    dispatch(db, request.app.state.settings, job_id)
    return progress(db, job)


def checkpoint(db, job, step):
    job.step = step
    db.commit()


def run_job(settings, job_id, models=None):
    if type(job_id) is not int or not 0 < job_id < 2**31:
        return
    engine = engine_for(settings)
    try:
        # This transaction owns only a per-job lock. A killed worker releases it,
        # while the separate session durably records each completed step.
        with engine.begin() as guard, Session(engine) as db:
            if not claim(guard, job_id):
                return
            job = db.get(ImportJob, job_id)
            if job is None or job.status not in {"queued", "processing"}:
                return
            db.info["actor"] = JobActor(job.actor_id, job.workspace_id)
            version = db.get(DocumentVersion, job.version_id)
            doc_id = version.document_id
            if db.get(Document, doc_id, with_for_update=True).deleted:
                return
            job.status, job.error = "processing", None
            job.attempts += 1
            checkpoint(db, job, "reading")
            try:
                if version.status != "indexed":
                    if not count_chunks(db, version.id):
                        get_document(db, doc_id, write=True)
                        raw = ObjectStore(settings).get(version)
                        get_document(db, doc_id, write=True)
                        checkpoint(db, job, "extracting")
                        parts = list(parse_file(version, raw))
                        with db.no_autoflush:
                            lock_writable_document(db, doc_id)
                        add_chunks(db, version, parts)
                    else:
                        lock_writable_document(db, doc_id)
                    checkpoint(db, job, "embedding")
                    # Publish and mark the job ready in a single transaction.
                    index_document(db, job.version_id, models or Ollama(settings), commit=False)
                    db.flush()
                doc = lock_writable_document(db, doc_id)
                job.status, job.retryable = "ready", False
                checkpoint(
                    db, job, "complete" if doc.active_version_id == version.id else "superseded"
                )
            except (HTTPException, StorageError) as error:
                db.rollback()
                # Access loss supersedes transient errors. Never schedule a new
                # attempt for a revoked submitter or overwrite a deletion tombstone.
                try:
                    lock_writable_document(db, doc_id)
                except HTTPException as denied:
                    if not db.get(Document, doc_id).deleted:
                        failure(db, settings, job, denied)
                else:
                    failure(db, settings, job, error)
    finally:
        engine.dispose()


def failure(db, settings, job, error):
    transient = isinstance(error, StorageError) or error.status_code in {502, 503, 504}
    job.failures += 1
    revoked = isinstance(error, HTTPException) and error.status_code in {403, 404}
    job.retryable = transient or revoked or error.status_code == 409
    if revoked:
        job.error = "Write access lost. Retry with a permitted editor or owner."
    elif transient:
        job.error = "Check the local model and object services, then retry."
    elif isinstance(error.detail, dict):
        job.error = "No extractable text. Upload a text PDF."
        db.get(DocumentVersion, job.version_id).ocr_pages = error.detail.get("pages", [])
    else:
        job.error = str(error.detail)
    if transient and job.failures < 3:
        job.status, job.step = "queued", "backoff"
        dispatch(db, settings, job.id, 2**job.failures)
    else:
        job.status = "failed"
        version = db.get(DocumentVersion, job.version_id)
        if version.status != "indexed":
            version.status = "failed"
        db.commit()
