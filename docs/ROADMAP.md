# Atlas AI roadmap

This revision includes all eight phases. The branch names below identify each delivery checkpoint. Phase 8 builds on the verified Phase 7 revision and keeps OCR in a separate experiment. See the [task evidence](../TASKS.md) and [development rules](../AGENTS.md).

| Phase branch | Verified checkpoint | Scope and outstanding evidence |
| --- | --- | --- |
| `codex/phase-1` | 40a8eec | Local bilingual questions, exact text lines, conflicts and refusals. |
| `codex/phase-2` | 3fc51b8 | Versioned documents, text PDFs, DOCX, workers, recovery and historical links. |
| `codex/phase-3` | 7a9c471 | Interactive reader, streamed progress, persistent conversations and mobile source navigation. |
| `codex/phase-4` | cd6efa9 | Dense selected on development data. Independent performance remains unmeasured. |
| `codex/phase-5` | be70b83 | Workspace roles, document grants, candidate filtering and revocation in local tests. No external security certification. |
| `codex/phase-6` | f0cf965 | Evaluation tooling and provisional smoke report. Human label review 0/96, independent inference and blind judgments pending. |
| `codex/phase-7` | d1e0a73 | Reproducible local stack, clean checkout, CI and guided demo. Desktop for Mac is the verified environment. |
| `codex/phase-8` | [Paired comparison](VISUAL_COMPARISON.md) | OCR restricted to generated English pages in a disposable lab. Latency exceeded the on-demand limit on repeat. No general scan support, human validation or VLM measurement. |

The eight original milestones run locally. A separate [public reader](PUBLIC_DEMO.md) serves four original manuals and anonymous, single-turn questions. Private uploads, accounts and optional experiments remain local. Treat uploaded content as untrusted.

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
