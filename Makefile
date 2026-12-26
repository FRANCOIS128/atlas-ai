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

# Every new test defaults to the integration job until explicitly classified.
UNIT_MODULES := comparison compose_runtime decision delivery_docs demo_checks demo_stack devset doctor \
	eval_blind eval_citations eval_data eval_evidence eval_journal eval_metrics \
	eval_overlap eval_protocol eval_report eval_resources extraction metrics replay_dev reproduce validation
PERMISSION_MODULES := workspace_migration job_scope account auth teams document_access \
	writable candidate_access history_access source_revocation job_revocation permission_matrix
UNIT_FILES := $(addsuffix .py,$(addprefix tests/test_,$(UNIT_MODULES)))
PERMISSION_FILES := $(addsuffix .py,$(addprefix tests/test_,$(PERMISSION_MODULES)))

.PHONY: test-unit test-integration permission-check schema-check service-report
test-unit:
	$(UV) run --locked pytest -q $(UNIT_FILES)

test-integration:
	$(UV) run --locked pytest -q $(addprefix --ignore=,$(UNIT_FILES) $(PERMISSION_FILES))

permission-check: db
	$(UV) run --locked pytest -q $(PERMISSION_FILES)

schema-check: migrate
	$(UV) run --locked alembic check

service-report:
	docker compose ps -a --format '{{.Service}} {{.State}} {{.Health}} {{.ExitCode}}'
	$(UV) run --locked python -c 'from scripts.doctor import Settings, service_checks; errors = list(service_checks(Settings())); print(*errors, sep="\n"); raise SystemExit(bool(errors))'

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

.PHONY: web-types web-tests browser-smoke
web-types:
	npm --prefix web run typecheck

web-tests:
	npm --prefix web run test:auth
	npm --prefix web run test:stream
	cd web && node_modules/.bin/tsx --test checks/i18n.test.ts

browser-smoke:
	$(UV) run --locked python -m scripts.web_check

web-check: web-build
	$(MAKE) browser-smoke

.PHONY: i18n-check
i18n-check: db web-build
	$(UV) run --locked python -m scripts.i18n_check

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

.PHONY: replay reproduce-live
replay:
	$(UV) run --locked python -m scripts.reproduce

reproduce-live:
	$(UV) run --locked python -m scripts.reproduce --live

.PHONY: visual-engine
visual-engine:
	@command -v swiftc >/dev/null || { echo "The local OCR experiment requires macOS with Swift and Vision."; exit 1; }
	mkdir -p .cache
	swiftc visual/recognize.swift -o .cache/nacre-vision

.PHONY: visual-browser
visual-browser: visual-engine web-build
	$(UV) run --locked python -m visual.browser

.PHONY: visual-replay visual-live visual-demo
visual-replay:
	$(UV) run --locked python -m visual.delivery

visual-live: visual-engine
	$(UV) run --locked python -m visual.delivery --live

visual-demo: visual-engine web-build
	ATLAS_VISUAL_LAB=1 $(UV) run --locked python -m visual.demo
