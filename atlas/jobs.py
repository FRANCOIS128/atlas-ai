"""Recoverable, version-scoped imports with ID-only broker messages."""

from fastapi import APIRouter, HTTPException, Request, UploadFile
from kombu.exceptions import OperationalError
from pydantic import BaseModel
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.access import visible
from atlas.collections import require_collection
from atlas.database import Chunk, Document, DocumentVersion, ImportJob, engine_for
from atlas.documents import CollectionFilter, add_chunks, get_document, parse_file, prepare_upload
from atlas.models import Ollama
from atlas.retrieval import DB, index_document
from atlas.storage import ObjectStore, StorageError
from atlas.worker import application

router = APIRouter(prefix="/imports")
LOCK_NAMESPACE = 18642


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


def get_job(db, job_id, *, write=False):
    job = db.get(ImportJob, job_id)
    if job is None or job.workspace_id != db.info["actor"].workspace_id:
        raise HTTPException(404, "Unknown import.")
    get_document(db, db.get(DocumentVersion, job.version_id).document_id, lock=write, write=write)
    return job


def count_chunks(db, version_id):
    return db.scalar(select(func.count(Chunk.id)).where(Chunk.version_id == version_id))


def progress(db, job):
    version = db.get(DocumentVersion, job.version_id)
    return summarize(job, version, count_chunks(db, version.id))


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
    return [
        ListedImport(
            **summarize(job, version, count).model_dump(),
            filename=version.filename,
            number=version.number,
        )
        for job, version, count in rows
    ]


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
                        raw = ObjectStore(settings).get(version)
                        get_document(db, doc_id, lock=True)
                        checkpoint(db, job, "extracting")
                        parts = list(parse_file(version, raw))
                        get_document(db, doc_id, lock=True)
                        add_chunks(db, version, parts)
                    get_document(db, doc_id, lock=True)
                    checkpoint(db, job, "embedding")
                    index_document(db, job.version_id, models or Ollama(settings))
                doc = get_document(db, doc_id, lock=True)
                job.status, job.retryable = "ready", False
                checkpoint(
                    db, job, "complete" if doc.active_version_id == version.id else "superseded"
                )
            except (HTTPException, StorageError) as error:
                db.rollback()
                if not db.get(Document, doc_id, with_for_update=True).deleted:
                    failure(db, settings, job, error)
    finally:
        engine.dispose()


def failure(db, settings, job, error):
    transient = isinstance(error, StorageError) or error.status_code in {502, 503, 504}
    job.failures += 1
    job.retryable = transient or error.status_code == 409
    if transient:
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
        db.get(DocumentVersion, job.version_id).status = "failed"
        db.commit()
