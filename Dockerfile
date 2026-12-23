FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN python -m pip install --no-cache-dir uv==0.14.0 \
    && uv sync --locked --no-dev --no-cache
COPY atlas/*.py ./atlas/
USER nobody
CMD ["/app/.venv/bin/python", "-m", "atlas.worker"]
