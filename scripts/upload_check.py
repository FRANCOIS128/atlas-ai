"""Exercise browser uploads and worker recovery on one disposable library."""

import json
import os
import socket
import subprocess
from base64 import b64encode

from scripts.lifecycle import pdf_manual
from scripts.local_models import local_models
from scripts.sandbox import credentials, isolated_database
from scripts.test_worker import worker
from scripts.web_check import workspace


def check_uploads():
    with isolated_database() as settings, workspace(settings) as (web_url, api_url):
        env = dict(
            os.environ,
            ATLAS_WEB_URL=web_url,
            ATLAS_API_URL=api_url,
            ATLAS_UPLOAD_RUN=settings.db_name,
        )

        def check(stage, data=b""):
            subprocess.run(
                ["node", "checks/uploads.mjs", stage],
                input=json.dumps(
                    {"credentials": credentials(settings), "pdf": b64encode(data).decode()}
                ),
                text=True,
                cwd="web",
                env=env,
                timeout=max(180, settings.model_timeout * 3),
                check=True,
            )

        # Reuse the exact PDF bytes, including the generated file identifier.
        first = pdf_manual(24)
        check("queue", first)
        with local_models(settings):
            with worker(settings):
                check("ready", first)
            # Only this consumer sees a closed Ollama port. The original remains active.
            with socket.socket() as closed:
                closed.bind(("127.0.0.1", 0))
                offline = settings.model_copy(update={"ollama_port": closed.getsockname()[1]})
                with worker(offline):
                    check("update", pdf_manual(58))
            with worker(settings):
                check("recover")


if __name__ == "__main__":
    check_uploads()
