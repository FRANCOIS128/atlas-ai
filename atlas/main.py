import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from atlas.answers import router as answers_router
from atlas.collections import router as collections_router
from atlas.config import Settings
from atlas.conversations import router as conversations_router
from atlas.database import (
    Chunk,
    Collection,
    Conversation,
    Document,
    DocumentVersion,
    ImportJob,
    Message,
    PendingOriginal,
    engine_for,
)
from atlas.documents import router as documents_router
from atlas.jobs import router as imports_router
from atlas.models import Ollama
from atlas.originals import OriginalUploads
from atlas.retrieval import router as retrieval_router
from atlas.storage import MissingOriginal, ObjectStore, StorageError
from atlas.stream import router as stream_router


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            try:
                app.state.uploads.recover()
            except SQLAlchemyError:
                logging.getLogger(__name__).warning(
                    "Upload recovery deferred until the database is ready."
                )
            yield
        finally:
            app.state.uploads.close()
            app.state.engine.dispose()

    app = FastAPI(title="Atlas AI", lifespan=lifespan)
    app.state.settings = settings or Settings()

    app.state.engine = engine_for(app.state.settings)
    app.state.models = Ollama(app.state.settings)
    app.state.storage = ObjectStore(app.state.settings)
    app.state.uploads = OriginalUploads(app.state.settings, app.state.storage)

    @app.exception_handler(StorageError)
    def unavailable(request, exc):
        if isinstance(exc, MissingOriginal):
            return JSONResponse({"detail": "Original file unavailable for this version."}, 410)
        return JSONResponse({"detail": "Local object store unavailable. Retry the request."}, 503)

    app.include_router(collections_router)
    app.include_router(conversations_router)
    app.include_router(stream_router)
    app.include_router(imports_router)
    app.include_router(documents_router)
    app.include_router(retrieval_router)
    app.include_router(answers_router)

    @app.get("/ready")
    def ready():
        try:
            with app.state.engine.connect() as conn:
                for table in (Collection, Conversation, Message, PendingOriginal):
                    conn.execute(select(table).limit(0))
                conn.execute(select(ImportJob).limit(0))
                conn.execute(
                    select(Document, DocumentVersion, Chunk)
                    .select_from(Chunk)
                    .join(Document, Document.id == Chunk.document_id)
                    .join(DocumentVersion, DocumentVersion.id == Chunk.version_id)
                    .limit(0)
                )
        except SQLAlchemyError:
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ready"}

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "atlas-ai"}

    return app


if __name__ == "__main__":
    config = Settings()
    logging.basicConfig(level=config.log_level, format="%(levelname)s %(name)s %(message)s")
    uvicorn.run(
        create_app(config),
        host="127.0.0.1",
        port=config.port,
        log_level=config.log_level.lower(),
        access_log=False,
    )
