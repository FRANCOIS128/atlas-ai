"""Serve the disposable experiment on loopback only."""

import uvicorn

from atlas.config import Settings
from visual.lab import create_lab

if __name__ == "__main__":
    settings = Settings()
    uvicorn.run(
        create_lab(settings),
        host="127.0.0.1",
        port=settings.port,
        log_level="warning",
        access_log=False,
    )
