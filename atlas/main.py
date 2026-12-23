import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware

from atlas import access, auth, teams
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


class NoStore:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def forward(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["cache-control"] = "no-store"
                headers["x-content-type-options"] = "nosniff"
            await send(message)

        await self.app(scope, receive, forward)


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
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )
    app.add_middleware(NoStore)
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

    @app.exception_handler(SQLAlchemyError)
    def database_unavailable(request, exc):
        return JSONResponse({"detail": "Database unavailable."}, 503)

    @app.exception_handler(RequestValidationError)
    def invalid_input(request, exc):
        return JSONResponse({"detail": "Invalid request."}, 422)

    app.include_router(auth.router)
    app.include_router(teams.router, dependencies=[Depends(auth.require_session)])
    for router in (
        access.router,
        collections_router,
        conversations_router,
        stream_router,
        imports_router,
        documents_router,
        retrieval_router,
        answers_router,
    ):
        app.include_router(router, dependencies=[Depends(auth.library_access)])

    @app.get("/ready")
    def ready():
        try:
            with app.state.engine.connect() as conn:
                for table in (
                    Collection,
                    Conversation,
                    Message,
                    PendingOriginal,
                    auth.LoginSession,
                ):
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
