.PHONY: setup serve lint test
setup:
	uv sync --locked

serve:
	uv run --locked python -m atlas.main

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .

test:
	uv run --locked pytest -q

.PHONY: db migrate stop
db:
	docker compose up -d --wait db

migrate:
	uv run --locked alembic upgrade head

stop:
	docker compose stop db

.PHONY: test-real
test-real:
	ATLAS_REAL=1 uv run --locked pytest -q -s
