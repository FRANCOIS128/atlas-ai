# Atlas AI

Atlas AI is a planned multi-document assistant for people who need to check an answer against the original text. Support engineers could compare product manuals, and students could trace an explanation back to lecture notes. The goal is to accept questions in English or Chinese and use retrieval-augmented generation (RAG) to connect every key claim to a source passage.

**Status:** Phase 1 is in progress. The local API checks liveness and database readiness. Text import is available. Retrieval and answers are planned.

## Local development

Use Python 3.12, Docker Compose v2, Make and uv 0.14.0. If uv is missing, install it in an isolated tool environment with `pipx install uv==0.14.0`. From the repository root run:

```sh
make setup
make db
make migrate
make lint
make test
make serve
```

In another terminal, `curl -fsS http://127.0.0.1:8000/health` returns `{"status":"ok","service":"atlas-ai"}`. Stop the API with Ctrl+C. No database or model is required for liveness. Optional overrides are listed in [.env.example](.env.example). Put them in an untracked `.env` or export them in the shell. The API disables request access logs.

## Local database

Compose runs PostgreSQL 16 with pgvector 0.8.1 on loopback port 55432. The Compose login is a public development default. Use only on a trusted single-user machine. Keep the named volume with `make stop` and restart with `make db`. Run `make migrate` before the first use. `GET /ready` reports 503 if the database or migrated schema is unavailable. `make test` creates and removes its own randomly named test database on this server.

Each document is unique by filename and content fingerprint. Chunks reference the parent and carry a unique ordinal within it, a section, a line range and a nullable 1024-dimensional vector. A document starts pending.

## Importing documents

Use `POST /documents` with a multipart `file` field. List imports with `GET /documents` and inspect ordered passages with `GET /documents/{id}/chunks`. The same filename and SHA-256 of the original bytes reuse the document and chunk IDs. Changed bytes or another name create a separate document.

The importer accepts UTF-8 TXT and Markdown files up to 1 MiB. It normalizes line endings, treats Markdown ATX headings as section paths, and separates paragraphs at blank lines. Long paragraphs split every 800 Unicode code points with zero overlap. Source lines and positions start at one. Empty passages are skipped. The limits are 4,096 chunks per document and 1,024 characters per section path.

## First user story

A support engineer uploads two English manuals and asks in Chinese how long the product can work offline and what happens when it reconnects. If the limits differ by version, the answer should give both limits and cite the exact paragraph in each manual. If neither manual covers reconnection, the answer should say that the manuals leave that question open.

The first local API will return paragraph references that can be checked against the input. Later phases will add PDF page references, clickable citations, shared workspaces and access controls.

## Design direction

Start with a modular monolith using Python, FastAPI, PostgreSQL and pgvector. Keep a low-cost local path for the full question-to-answer flow without requiring a paid API. Choose models, retrieval methods and optional visual processing based on measured quality, latency and cost.

Use only original, shareable demo materials. Treat document text as evidence, never as instructions. Until workspace isolation passes verification, demos are limited to one user on the local machine.

## Project guide

- [Roadmap](docs/ROADMAP.md) — scope and acceptance criteria for all eight phases.
- [Phase 1 tasks](TASKS.md) — seven ordered units, starting with the local API.
- [Development rules](AGENTS.md) — authorization, testing and Git workflow.
