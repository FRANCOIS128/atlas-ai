import logging

import uvicorn
from fastapi import FastAPI

from atlas.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="Atlas AI")
    app.state.settings = settings or Settings()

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
