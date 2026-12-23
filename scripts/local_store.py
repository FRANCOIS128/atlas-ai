"""Provision private local Compose settings without printing the generated secret."""

import os
import secrets
import sys
import time
from pathlib import Path

import httpx2 as http

from atlas.config import Settings


def initialize():
    target = Path(".cache/local-minio.env")
    target.parent.mkdir(exist_ok=True)
    try:
        fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return
    with os.fdopen(fd, "w") as config:
        config.write(f"MINIO_ROOT_PASSWORD={secrets.token_hex(32)}\n")


def wait():
    url = f"http://127.0.0.1:{Settings().minio_port}/minio/health/ready"
    with http.Client(timeout=1, trust_env=False) as client:
        for _ in range(60):
            try:
                if client.get(url).is_success:
                    return
            except http.TransportError:
                pass
            time.sleep(0.5)
    raise RuntimeError("Local MinIO did not become ready. Check docker compose ps.")


if __name__ == "__main__":
    {"init": initialize, "wait": wait}[sys.argv[1]]()
