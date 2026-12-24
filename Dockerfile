FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN python -m pip install --no-cache-dir uv==0.14.0 \
    && uv sync --locked --no-dev --no-cache
COPY atlas/*.py ./atlas/
COPY alembic.ini ./
COPY migrations/env.py ./migrations/
COPY migrations/versions/*.py ./migrations/versions/
COPY scripts/account.py scripts/container_runtime.py ./scripts/
COPY evaluation/protocol.py evaluation/freeze.json evaluation/freeze.sha256 ./evaluation/
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
USER nobody
CMD ["/app/.venv/bin/python", "-m", "atlas.worker"]
