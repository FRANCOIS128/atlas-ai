"""Container-only entry points. The host API keeps its loopback allowlist."""

import socket
import sys
import time

from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from atlas.config import Settings
from atlas.main import create_app
from atlas.models import Ollama
from atlas.storage import ObjectStore, StorageError, storage_errors
from atlas.worker import application as celery
from evaluation.protocol import frozen


def application():
    app = create_app()
    # The reader connects by fixed Compose DNS name after checking the browser origin.
    trusted = next(m for m in app.user_middleware if m.cls is TrustedHostMiddleware)
    trusted.kwargs["allowed_hosts"] = [*trusted.kwargs["allowed_hosts"], "api"]
    return app


def models(settings):
    try:
        service = Ollama(settings.model_copy(update={"model_timeout": 5}))
        inventory = {m["name"]: m["digest"] for m in service.request("tags")["models"]}
        expected = frozen()["models"]
        if (
            set(expected) == {settings.embedding_model, settings.chat_model}
            and expected.items() <= inventory.items()
        ):
            return
    except (HTTPException, TypeError, KeyError):
        pass
    raise RuntimeError(
        "Check local model tags, digests and Docker Desktop access to host.docker.internal."
    ) from None


def wait_storage(probe, interval=1, attempts=30):
    for _ in range(attempts):
        try:
            probe()
            return
        except (StorageError, OSError):
            time.sleep(interval)
    raise RuntimeError("MinIO unavailable. Check the project volumes and local configuration.")


def migrate(settings):
    def probe():
        with storage_errors():
            ObjectStore(settings).client.bucket_exists(ObjectStore.bucket)

    wait_storage(probe)
    models(settings)
    command.upgrade(Config("alembic.ini"), "head")


def ping(settings):
    worker = f"atlas-{settings.db_name}@{socket.gethostname()}"
    result = celery(settings).control.inspect(destination=[worker], timeout=3).ping()
    if not result or result.get(worker, {}).get("ok") != "pong":
        raise SystemExit("No worker response")


if __name__ == "__main__":
    {"migrate": migrate, "ping": ping}[sys.argv[1]](Settings())
