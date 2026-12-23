UV ?= $(if $(wildcard .cache/bin/uv),.cache/bin/uv,uv)

.PHONY: setup serve lint test
setup:
	$(UV) sync --locked

serve:
	$(UV) run --locked python -m atlas.main

lint:
	$(UV) run --locked ruff check .
	$(UV) run --locked ruff format --check .

test:
	$(UV) run --locked pytest -q

.PHONY: db migrate stop
db:
	$(UV) run --locked python -m scripts.local_store init
	docker compose up -d --wait db minio redis
	$(UV) run --locked python -m scripts.local_store wait

migrate:
	$(UV) run --locked alembic upgrade head

stop:
	docker compose --profile worker stop worker redis minio db

.PHONY: test-real
test-real:
	ATLAS_REAL=1 $(UV) run --locked pytest -q -s

.PHONY: demo
demo: db
	$(UV) run --locked python -u -m scripts.demo

.PHONY: models
models:
	$(UV) run --locked python -m scripts.local_models

.PHONY: worker
worker:
	$(UV) run --locked python -m atlas.worker

.PHONY: lifecycle
lifecycle: db
	$(UV) run --locked python -u -m scripts.lifecycle
