"""Run one local Celery consumer for the lifetime of an isolated test or demo."""

import os
import subprocess
import sys
from contextlib import contextmanager

from atlas.config import Settings


@contextmanager
def worker(settings: Settings):
    # A worker must use the same database, Redis queue and loopback services as the API.
    env = dict(os.environ)
    for key, value in settings.model_dump().items():
        env[f"ATLAS_{key.upper()}"] = str(value)
    process = subprocess.Popen(
        [sys.executable, "-m", "atlas.worker"],
        env=env,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=7)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
