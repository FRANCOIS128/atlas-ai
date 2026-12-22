# Atlas AI

Atlas AI is a planned multi-document assistant for people who need to check an answer against the original text. Support engineers could compare product manuals, and students could trace an explanation back to lecture notes. The goal is to accept questions in English or Chinese and use retrieval-augmented generation (RAG) to connect every key claim to a source passage.

**Status:** Phase 1 is in progress. The local API checks liveness and database readiness. It supports import, search and evidence-based answers.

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

## One-command demo

After installing the prerequisites and pulling the two models below, run `make demo`. It starts the Compose database, uses a running loopback Ollama or launches one temporarily, and runs the API on an ephemeral local port. It removes only its own generated test databases. Stop the database with `make stop`. For the normal API and real model tests, use `make models` in a separate terminal if Ollama is stopped.

The demonstration imports [Finch](examples/finch.md) and [Heron](examples/heron.md) twice and starts a second API process. The checks require stable document IDs, a separate citation per comparison fact, exact matches against the original line ranges and no citations for an unknown policy. A new database then receives a modified copy of one fact.

**Observed on Ollama 0.40.25.** With `qwen3-embedding:0.6b` and `qwen3:4b-instruct`, the Chinese comparison returned 20 seconds for Finch and 90 seconds for Heron. Manual inspection confirmed that line 5 of each English manual states its respective replay duration. Neither manual mentions refunds. The model declined the refund question. Changing only the Finch replay duration to 47 seconds changed the answer to 47 seconds.

## Local database

Compose runs PostgreSQL 16 with pgvector 0.8.1 on loopback port 55432. The Compose login is a public development default. Use only on a trusted single-user machine. Keep the named volume with `make stop` and restart with `make db`. Run `make migrate` before the first use. `GET /ready` reports 503 if the database or migrated schema is unavailable. `make test` creates and removes its own randomly named test database on this server.

Each document is unique by filename and content fingerprint. Chunks reference the parent and carry a unique ordinal within it, a section, a line range and a nullable 1024-dimensional vector. A document starts pending.

## Importing documents

Use `POST /documents` with a multipart `file` field. List imports with `GET /documents` and inspect ordered passages with `GET /documents/{id}/chunks`. The same filename and SHA-256 of the original bytes reuse the document and chunk IDs. Changed bytes or another name create a separate document.

The importer accepts UTF-8 TXT and Markdown files up to 1 MiB. It normalizes line endings, treats Markdown ATX headings as section paths, and separates paragraphs at blank lines. Long paragraphs split every 800 Unicode code points with zero overlap. Source lines and positions start at one. Empty passages are skipped. The limits are 4,096 chunks per document and 1,024 characters per section path.

## Vector search

Run Ollama locally with `OLLAMA_NO_CLOUD=1 ollama serve`, then `ollama pull qwen3-embedding:0.6b` in a second terminal. The server connects only to 127.0.0.1 on the configured port (11434 by default). No model is required for the default test suite, which substitutes test vectors. Use `make test-real` for the additional live ranking test.

Uploads persist the source before synchronous indexing. Re-upload the same file or send `POST /documents/{id}/index` to retry after a failure. Only fully indexed documents appear in `POST /search`. Send a JSON body such as `{"query":"How long does offline mode last?", "top_k":3}`. The limit defaults to 5 and must be between 1 and 10.

Search uses exact pgvector cosine distance with 1 minus distance as the score. Each document stores the Ollama tag and digest. A mismatch returns 409. Restore the previous model or use a separate empty database. A different dimension requires a schema migration. The default embedding has 1,024 dimensions.

A local run with Ollama 0.40.25 and Qwen3 Embedding 0.6B (digest `ac6da0dfba84`) ranked the three English passages for “离线时能保存多少条消息？” as `messages.md` (0.82753), `drafts.md` (0.59916) and `screen.md` (0.39817). These are observed similarities for this fixture, not calibrated confidence scores.

## Grounded answers

With the same local Ollama service running, use `ollama pull qwen3:4b-instruct`. Send a JSON body such as `{"question":"离线时能保存多少条消息？", "top_k":5}` to `POST /ask`. The API sends retrieved passages to the local model as data, with no tools. It requests a structured list of claims, each with a source identifier and a verbatim quote. The server validates identifiers against that retrieval, checks quote membership, checks numeric tokens, and attaches the actual source text and line range. Citation numbers are local to each answer. The persistent locator is the chunk ID.

An answer has status `answered`, `insufficient_evidence` or `empty_library`. The latter two return no citations. A model mismatch (409), malformed output or invalid citation (502), unavailable model (503) or timeout (504) also returns no citations. Check the cited text before relying on an answer. Structural checks cannot establish that a claim logically follows from its source or exclude every prompt injection.

## First user story

A support engineer uploads two English manuals and asks in Chinese how long the product can work offline and what happens when it reconnects. If the limits differ by version, the answer should give both limits and cite the exact paragraph in each manual. If neither manual covers reconnection, the answer should say that the manuals leave that question open.

The local API returns paragraph references that can be checked against the input. Later phases will add PDF page references, clickable citations, shared workspaces and access controls.

## Design direction

Start with a modular monolith using Python, FastAPI, PostgreSQL and pgvector. Keep a low-cost local path for the full question-to-answer flow without requiring a paid API. Choose models, retrieval methods and optional visual processing based on measured quality, latency and cost.

Use only original, shareable demo materials. Treat document text as evidence, never as instructions. Until workspace isolation passes verification, demos are limited to one user on the local machine.

## Project guide

- [Roadmap](docs/ROADMAP.md) — scope and acceptance criteria for all eight phases.
- [Phase 1 tasks](TASKS.md) — seven ordered units, starting with the local API.
- [Development rules](AGENTS.md) — authorization, testing and Git workflow.
