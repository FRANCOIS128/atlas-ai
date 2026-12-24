UV ?= $(if $(wildcard .cache/bin/uv),.cache/bin/uv,uv)

.DEFAULT_GOAL := setup
.PHONY: setup serve lint test

# Resolve uv before running commands that require the locked Python environment.
.PHONY: check-uv doctor doctor-running
check-uv:
	@$(UV) --version >/dev/null 2>&1 || { echo "Install uv 0.14.0 or set UV to its executable path." >&2; exit 1; }

doctor: check-uv
	$(UV) run --locked python -m scripts.doctor

doctor-running: check-uv
	$(UV) run --locked python -m scripts.doctor --running

setup: check-uv
	$(UV) sync --locked

serve:
	$(UV) run --locked python -m atlas.main

lint:
	$(UV) run --locked ruff check .
	$(UV) run --locked ruff format --check .

test:
	$(UV) run --locked pytest -q

.PHONY: permission-check
permission-check: db
	$(UV) run --locked pytest -q \
		tests/test_workspace_migration.py tests/test_job_scope.py \
		tests/test_account.py tests/test_auth.py tests/test_teams.py \
		tests/test_document_access.py tests/test_writable.py \
		tests/test_candidate_access.py tests/test_history_access.py \
		tests/test_source_revocation.py tests/test_job_revocation.py \
		tests/test_permission_matrix.py

.PHONY: db migrate stop
db:
	$(UV) run --locked python -m scripts.local_store init
	docker compose up -d --wait db minio redis
	$(UV) run --locked python -m scripts.local_store wait

migrate:
	$(UV) run --locked alembic upgrade head

stop:
	docker compose --profile stack stop

.PHONY: stack stack-status stack-stop
stack: check-uv
	$(UV) run --locked python -m scripts.local_store init
	docker compose --profile stack up -d --build --wait --wait-timeout 240

stack-status:
	docker compose --profile stack ps -a

stack-stop: stop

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

.PHONY: web-setup web-dev web-build web web-check
web-setup:
	cd web && npm ci --no-fund --no-audit

web-dev:
	cd web && NEXT_TELEMETRY_DISABLED=1 npm run dev

web-build:
	cd web && NEXT_TELEMETRY_DISABLED=1 npm run build && npm run typecheck

web:
	cd web && NEXT_TELEMETRY_DISABLED=1 npm start

web-check: web-build
	$(UV) run --locked python -m scripts.web_check

.PHONY: upload-check
upload-check: web-build
	$(UV) run --locked python -m scripts.upload_check

.PHONY: reader-check
reader-check: db web-build
	$(UV) run --locked python -m scripts.reader_check

.PHONY: team-check
team-check: db web-build
	$(UV) run --locked python -m scripts.team_check

.PHONY: reranker
reranker:
	$(UV) sync --locked --extra rerank
	$(UV) run --locked --extra rerank python -m scripts.fetch_reranker

.PHONY: benchmark
benchmark: db
	$(UV) run --locked --extra rerank python -u -m experiments.compare
	$(UV) run --locked --extra rerank python -m experiments.report

.PHONY: evaluation-report evaluation-smoke
evaluation-report:
	$(UV) run --locked python -m evaluation.report --check

evaluation-smoke:
	$(UV) run --locked python -m evaluation.report --new-smoke

.PHONY: showcase showcase-check showcase-stop
showcase: check-uv
	$(UV) run --locked python -m scripts.showcase start

showcase-check: check-uv
	$(UV) run --locked python -m scripts.showcase check

showcase-stop: check-uv
	$(UV) run --locked python -m scripts.showcase stop
