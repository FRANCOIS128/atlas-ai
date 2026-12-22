# Atlas AI roadmap

All eight phases are planned. Each requires a separate start instruction. The [Phase 1 checklist](../TASKS.md) breaks down the first milestone. Follow the [development rules](../AGENTS.md) throughout.

Keep a modular monolith and a low-cost local path that needs no paid API. Use original, shareable examples only. Treat ingested content as untrusted data. Limit demos to one local user until Phase 5 passes. Public deployment always requires separate authorization.

## Phase 1 — Minimal local RAG

**Goal.** Answer English and Chinese questions over multiple text and Markdown documents through a local Python API.

**Scope.** Use FastAPI, PostgreSQL and pgvector for ingestion, paragraph-aware chunking, real embeddings, retrieval and evidence-based generation. Keep the API and demo single-user. Defer PDF and DOCX parsing, workers and UI.

**Acceptance.** On a clean local setup, ingest two English manuals and ask questions in both languages. Trace each key claim to an existing source paragraph. Show both sources for conflicting versions and identify missing evidence. Reproduce the flow with real models and no paid credentials.

## Phase 2 — Document processing

**Goal.** Keep citations usable as documents change and make long imports recoverable.

**Scope.** Add PDF and DOCX parsing, page and section metadata where available, version updates and deletion. Use local MinIO for objects and Celery with Redis for background jobs. Defer OCR and visual interpretation.

**Acceptance.** Locate a cited PDF page and a DOCX section in the originals. Repeat an upload and interrupt a job, then retry without duplicate active chunks. Surface failures and recover without manual database edits. Verify that replaced or deleted passages no longer appear in current results and old references never silently point to new text.

## Phase 3 — Interactive reading

**Goal.** Let a local user move from a question to the supporting text in a browser.

**Scope.** Build a Next.js, React and TypeScript interface for knowledge base selection, upload progress, server-sent events (SSE), chat history and citation navigation. Selection is a local filter. Access control comes in Phase 5.

**Acceptance.** Upload a document, see progress, ask a question, follow a streamed answer and reopen the chat. A citation opens the correct passage in the selected collection. Test an empty collection, an upload failure and an interrupted stream with visible recovery options.

## Phase 4 — Retrieval experiments

**Goal.** Determine which retrieval changes improve answers enough to justify added latency.

**Scope.** Freeze a bilingual development set with labeled relevant passages before tuning. Compare dense retrieval, keyword search, hybrid search with reciprocal rank fusion (RRF) and reranking on the same corpus. Reserve the Phase 6 holdout for evaluation.

**Acceptance.** Record the corpus, settings and cutoffs so each run can be repeated. Report gains, regressions and latency for each approach, with examples of questions that changed rank. Document the chosen baseline and the evidence for keeping or rejecting each change.

## Phase 5 — Workspace isolation

**Goal.** Restrict each request to the documents the authenticated user may access.

**Scope.** Introduce authentication, workspaces, membership roles and document permissions. Apply visibility constraints before retrieval. Enforce them across caches, logs, downloads and historical citations. Keep testing local and defer shared use until isolation passes.

**Acceptance.** Test two workspaces and users with different roles, including a revoked member. Verify allowed reads succeed and forbidden requests expose no content through search, answers, cached results, logs, downloads or old references. Check that inaccessible passages never enter the model context.

## Phase 6 — System evaluation

**Goal.** Measure the selected system on unseen, human-checked questions.

**Scope.** Keep an independent holdout separate from Phase 4 tuning. Include exact terms, cross-language questions, multi-document synthesis, conflicting versions and unanswerable questions.

**Acceptance.** Report Recall@K, MRR, citation support rate, correct abstentions and false refusals, p50/p95 latency and verifiable costs. State sample counts, denominators, K, hardware, model versions and measurement conditions. Separate automated checks from human judgments. Identify any unmeasured costs explicitly.

## Phase 7 — Reproducible delivery

**Goal.** Enable another developer to run the system and reproduce the reported results.

**Scope.** Deliver the complete Docker Compose stack, CI, an English README, startup and troubleshooting instructions, an architecture diagram, experiment instructions and a recorded or live demo. Public hosting is outside this milestone.

**Acceptance.** From a clean checkout, follow the documented steps to start the stack, run the checks and reproduce an evaluation run. Verify CI on the delivered revision. Demonstrate an actual answer, source navigation and an evidence gap with original, shareable manuals.

## Phase 8 — Optional multimodal extension

**Goal.** Test whether visual processing recovers evidence missed by text extraction.

**Scope.** Compare OCR or a vision-language model (VLM) with the text-only baseline on scans, tables and diagrams. Keep the local text path available.

**Acceptance.** Define success criteria before running the comparison. Use identical questions and documents, verify citations and report quality, latency and cost differences. Retain the extension only if the measured benefit justifies the trade-off. Otherwise record the result and keep the text baseline.
