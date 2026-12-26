# Public interactive demo

- [x] 1. Audited the local boundary, shareable manuals, Hobby plan and model catalogue. The existing 26 delivery checks and 37 web tests passed.

- [x] 2. Indexed eight source lines from four shareable manuals. Eleven Node tests verified bilingual BM25 ranking, file and line identity, ties and empty results.

- [x] 3. Verified 17 Node checks and live Q4_0 inference on original Finch comparisons in both languages. The Gateway required a card, so generation runs in-process. Added a rejection check after an inaccurate power-saving draft.

- [x] 4. Verified the 1440 px and 375 px Chrome reader with simulated inference and throttling. Both quotes, mobile focus, language switching, text safety and clearing passed alongside 17 Node tests.

- [x] 5. Passed 22 Node checks including UTC rollover and concurrent reservations, plus both Chrome fixtures. Private Blob initially returned 403. The live repeat reserved and released a lease and rejected a stale write with 412.

- [x] 6. Deployed 16 files to atlas-ai-reader on Hobby. All 23 Node checks passed. An anonymous production Chrome comparison returned 20, 47 and 27 seconds in 11.714 s. The full reader passed lint, 151 offline tests, 37 web tests, TypeScript, build and replay.

- [x] 6.1. Reproduced an unverified Chinese production paraphrase. Four local live Chinese prompts now preserve the exact duration. Verified product scope, missing policy evidence and storage-disabled Chrome with 23 Node checks and both browser fixtures. Routed favicon requests to the app icon.

- [x] 6.2. Reproduced the duplicate rewrite block with a failing regression before publication. Corrected the routing schema and passed all 24 offline demo tests.

- [x] 7. Passed the live desktop and mobile check on atlas-ai-reader.vercel.app. Verified both Finch highlights, Chinese R2, Heron WebM, a refusal, isolated tabs, real HTTP 429 and seven matching static files. Added the offline checks to CI. A clean demo install passed all 24 tests and browser fixtures. The local reader passed lint, 151 offline cases, 37 web tests, types, build and replay.

# English-first localisation

- [x] 1. Language provider and typed resources. Three unit tests, production build, TypeScript and three SSR checks passed with Chinese browser preferences.

- [x] 2. Globe switch and localised login. TypeScript, build and three resource tests passed. Headless Chrome with a Chinese locale verified keyboard switching, retained input, titles and reload at 1440 and 375 px with a simulated anonymous session.

- [x] 3. Translated the workspace, imports, reader, permissions, status updates and errors. Checked seven catalogue and UI rules, 25 stream checks, the production build, TypeScript and browser smoke flows.

- [x] 4. Added a per-turn language hint, editable examples and separate real Finch chats. Verified 42 targeted Python tests, build, browser smoke, offline replays and both languages with local Ollama across an API restart. Frozen inference still requires the original backend.

- [x] 5. Adjusted responsive controls, form validation and reader focus. Verified both languages at six widths from 320 to 1440 px, keyboard switching, citation continuity, the build, 37 frontend checks and two authenticated team sessions.

- [x] 5.1. Reproduced the Ubuntu reader failure at 901 px with wider glyph spacing. Increased the source column width and verified production build, keyboard focus, highlights and browser smoke at both breakpoints.

- [x] 6. Added the real browser language check and captured both interfaces with local Qwen and original manuals. Verified the Chrome restart, two live streams, upload continuity, retained draft, two line 5 citations, PDF and DOCX navigation, team access, OCR lab, offline replays, 413 Python tests including live cases and 37 frontend tests. The final guide and test changes also passed the unit suite, build and browser smoke checks.

- [x] 6.1. Shared the switch and header geometry and required eight pixels of control clearance. Verified the failure before the fix at 320, 390 and 768 px. Production build, browser smoke and the live bilingual check passed with refreshed screenshots.

# Phase 8 — Optional multimodal experiment

**Status:** 7 of 7 units complete. Phase 7 text retrieval remains the default.

- [x] **1. Freeze the paired protocol** — Locked Phase 7 d1e0a73, 14 requests, the scoring and cost gates before any comparison. Matched both live model digests. Lint and 26 protocol and documentation checks passed.
- [x] **2. Original fixtures and text baseline** — Verified the four deterministic Nacre PDF digests and all 14 cases. Real authenticated text control produced four answers and ten refusals. Docker API returned 500, so the paired runs use isolated native PostgreSQL 16.2, pgvector 0.6.2 and MinIO on loopback. Migrations, lint and seven visual tests passed. No human review.
- [x] **3. Page routing and region citations** — Added a bounded optional router with unrotated PDF points, display rectangles, immutable source IDs and no-store previews. Verified highlights at rotation, mixed-page deduplication, old versions, denial during rendering, logout and deletion. Lint and 26 checks passed with real storage and test embeddings.
- [x] **4. Local OCR** — Ran Apple Vision revision 3 locally on eight crops. Blank and stripe probes were withheld. Nine answers, four refusals and one rejected citation remain in the 14-row run. All nine returned previews matched their labeled page and region. Real Ollama and storage, 22 visual and 25 guide checks passed. See docs/LOCAL_OCR.md.
- [x] **5. Local vision eligibility** — The live Ollama catalog contained no local vision generator. The real crops differ but both yield identical node names. Checked Blue / Boost delays and units independently from answers. Timeout left OCR available. Lint and 29 checks passed. VLM inference and benefits remain unmeasured.
- [x] **6. Paired evidence and browser checks** — Recomputed page hits 6 to 12 and supported localized answers 4 to 9 of 12. Preserved the A3 validation failure. The pre-build reader timed out at login. After rebuilding, live browser tests verified both editions, zoom, rotated highlights, old citations, denial and the disabled path. Lint, 71 checks, 30 Node cases and three browser smoke scripts passed. See docs/VISUAL_COMPARISON.md.
- [x] **7. Retention decision and handoff** — Kept ordinary uploads text-only. The first pair qualified on demand. One repeat timed out during warm-up (504), then a fresh loopback model process reproduced every answer with a 7124 ms p95 increase, over budget. Archived both complete pairs. Lint, 81 visual and guide checks, 150 unit checks and offline replays passed. Playwright signed in to the disposable viewer demo, opened the 24-second scan and confirmed a warranty refusal. No human labels or VLM results.

**Pre-merge access check.** Reproduced editor imports and publication after a role downgrade. The lab now requires an owner through publication and directs retries to the guarded importer. Lint and 50 checks passed. Live browser checks confirmed both highlights, historical access, revocation and text-only operation.

**Pre-merge failure records.** Reproduced lost HTTP status on JSON and plain-text outages. Both now retain HTTP 503 without response content. Lint, 29 tests, both replays, a live answer and an injected database failure through FastAPI passed. All 56 archived responses passed the same schema check.

**Integration guide.** Updated the README and roadmap for a single checkout containing all eight phases. The optional lab stays isolated. Lint and 26 documentation checks passed.

# Phase 7 — Reproducible delivery

**Status:** 7 of 7 units complete. Phase 6 evaluation remains provisional.

- [x] **1. Dependencies and startup checks** — Pinned verified service and runtime images and documented host dependencies. Lint and 19 focused tests passed. The real worker image built, data checks found schema 0012 and both Ollama digests matched. Occupied ports and an offline model port failed with actionable diagnostics. See docs/STARTUP.md.
- [x] **2. Complete local Compose stack** — Started the isolated seven-service Compose stack on Docker Desktop. Verified worker indexing, model checks from containers, proxied login and origin denial, a real 20-second Finch answer and the same session and line 5 after stopping and restarting. 28 focused Python checks, 5 proxy and 25 stream checks passed with TypeScript and the image builds.
- [x] **3. Isolated repeatable demonstration** — The isolated recorder demo validated 20 and 47 seconds with line 5 sources, a refund refusal and viewer write denial. A real restart exposed a TIME_WAIT port check, now covered. A fresh run, restart, repeat and stop passed with two documents, one conversation and two messages. 23 focused tests passed. See docs/SHOWCASE.md.
- [x] **4. Quality gates and CI** — Split the read-only workflow into unit, integration and reader jobs. Locally passed 117 unit, 133 integration and 44 permission checks, 30 Node checks, TypeScript, production build and all three Playwright smoke scripts. Three opt-in live cases are separate. A deliberately closed Redis port produced a failing diagnostic. See docs/QUALITY.md.
- [x] **5. Experiment reproduction** — Replayed the Phase 4 rankings and summary and the Phase 6 provisional summary byte for byte. One new live run matched all eight statuses, ranked lists and answers and all six returned citations. Retained both validation failures. 124 offline tests and 55 focused checks passed. See docs/REPRODUCE.md.
- [x] **6. Reader documentation and live walkthrough** — Reworked the reader guide with an actual 1440 by 880 Playwright capture, local setup, architecture, two sequences and a timed demo script. Verified both English highlights and the refusal in a separate browser context. The PNG contains no text or EXIF metadata. All 145 offline checks passed, including 21 navigation and source checks.
  - **CI guide correction.** The clean checkout audit found a stale unit job command. The new comparison failed against the old guide and passed after documenting `make replay`. Lint, all 22 guide checks and the offline replay passed.
- [x] **7. Clean checkout acceptance** — Started from verified 8633783 in a separate clean clone and fresh Compose projects. Migrations, lint, 322 default tests, three additional live cases, 30 Node tests, the browser fixtures and live desktop and mobile reader passed. Verified restart, citations, viewer isolation and shutdown with volumes intact. Recorded the first browser timing failure and successful repeat. All 147 offline checks and replay passed with this checklist. See docs/CLEAN_CHECKOUT.md.

# Phase 6 — Independent evaluation

**Status:** 7 of 7 units complete. Formal acceptance requires human review.

- [x] **1. Product and protocol freeze** — Pinned product be70b83, prompt, models, hardware and scoring before creating any labels. Verified the live environment and drift guard. The pre-merge full suite passed 209 tests plus 29 client checks and two browser sessions.
- [x] **2. Independent questions and label review** — Prepared 24 original manuals across 12 families and 96 proposed questions, 48 in each language. Development overlap audit raised no lexical flags. Exported the review table and verified rejection of pending decisions. Eight tests passed. All 96 labels await human confirmation. No holdout inference.
- [x] **3. Auditable run journal** — Recorded ranks from the same authenticated answer call. Two live smoke invocations resumed at S02, preserving S01 invalid_citation and S02 answered. A killed subprocess resumed without rescoring. Thirteen tests passed. See docs/EVALUATION_RUNNER.md.
- [x] **4. Evidence and answer metrics** — Checked ranks, alternative evidence groups, claim markers, citation integrity, coverage and refusal denominators. All 19 evaluation tests passed. Pilot replay retained the invalid citation and verified the other answer's source. Six pilot questions were never run.
- [x] **5. Latency and resource accounting** — Verified nearest-rank percentiles, failures, warm-up separation and missing counters with 32 passing evaluation tests. A live one-question pilot recorded Ollama counters even for a rejected draft. Cold residency, energy, process memory and monetary costs remain unmeasured.
- [x] **6. Smoke execution and blind review** — Sealed the eight-question live smoke journal and two separate incomplete pilots. Four answers, two explicit refusals and two invalid citations were retained. The arithmetic and integrity checks passed with 42 evaluation tests. Both human axes are pending for six claims. See docs/EVALUATION_FAILURES.md.
- [x] **7. Provisional report and replay** — Published a provisional local report with exact JSON replay and a separate live rerun command. The fresh smoke run reproduced all eight statuses, answers and rule outcomes. Lint and Alembic passed, 251 tests passed in the default suite and all three opt-in local model tests passed separately (five SWIG deprecation warnings). See docs/EVALUATION_REPORT.md. Holdout acceptance is pending 96 human confirmations and subsequent blind review.

# Phase 5 — Workspace isolation

**Status:** 7 of 7 units complete.

- [x] **1. Workspace ownership and migration** — Migration 0009 refused an unnamed takeover, preserved historical IDs and evidence for the designated local owner, and rejected cross-workspace keys. Blank upgrades grant nothing. Fixed Alembic connection cleanup on refusal. The default suite passed 165 tests with three live tests skipped. See docs/ACCESS.md.
- [x] **2. Local authentication and revocable sessions** — Local operator provisioning uses Argon2id. Verified server expiry, replay after logout, failed-login limits and cross-origin rejection. A loopback production proxy restored the session and revoked it. The default suite passed 171 tests with three live checks skipped, plus 24 stream and three proxy tests. See docs/ACCESS.md.
- [x] **3. Team management and document grants** — Verified two workspaces, private threads, same-name files, editor and viewer limits, owner-managed grants, removal and concurrent last-owner protection. A live HTTP client observed upload 200, read 200, denied deletion 403, hidden chunks 404 and removal 403. Default suite passed 177 tests with three live checks skipped.
- [x] **4. Authorized candidate selection** — Applied workspace-grants-v1 inside both candidate SQL queries. Captured SQL rows, reranker passages and generation prompts across all four strategies. Twelve forbidden distractors never displaced the visible passage. Live four-route search and SSE returned only the allowed Finch source. All 48 live Dense rankings matched Phase 4. Default suite passed 180 tests with three live cases skipped.
- [x] **5. Revocation across delivery paths** — Real model and HTTP checks returned 200 then 404 on file, excerpt, context and history. Verified uncited dependencies, terminal SSE revocation, queued and in-flight imports and authorized retries. Default suite passed 199 tests with three live cases skipped before the final two metadata checks. All 21 targeted cases, the reader build and 28 protocol tests then passed.
- [x] **6. Team reader** — Two Chrome contexts with real local models read 47 and 20 seconds from same-name files, observed document 200/404/200 and workspace 403 before and after reload. Verified account switching, failed logout, batch cancellation, desktop and mobile citations and interruption recovery. Default suite passed 204 tests with three live cases skipped before adding deletion invalidation. Follow-up checks passed 21 backend and 29 client cases plus the production build.
- [x] **7. Permission regression and handoff** — The permission matrix passed all 44 cases. The default suite passed 206 with three optional cases skipped. All 209 passed with live services. Verified local RAG, four retrieval routes, desktop, mobile, upload recovery, and two isolated team sessions. Added Node protocol checks to CI. See docs/PERMISSION_CHECKS.md for the evidence, reproduction steps and remaining limits.

# Phase 4 — Retrieval experiments

**Status:** 7 of 7 units complete.

- [x] **1. Frozen development protocol** — Locked atlas-dev-v1 before ranking. Six original manuals contain 57 passages for 44 answerable and four unsupported requests. AI-authored labels use manifest digests and source lines. All four fixture and tamper checks passed. See experiments/dev/protocol.md.
- [x] **2. Dense baseline and metrics** — The live Qwen3 embedding baseline mapped all 57 paragraphs and saved all 48 rankings to experiments/results/dense.json. Macro Recall@5 was 0.9886 and MRR@5 was 0.9508. Rebuild with uv run --locked python -m experiments.baseline after make db. The focused suite passed 46 tests with two live tests skipped.
- [x] **3. Keyword retrieval** — PostgreSQL overlap put the expected evidence first on nine code, abbreviation and terminology probes including D01, D04, D27 and D34. Ran 15 focused tests with one live check skipped. Updated versions, deletion, empty filters, mixed case and near matches passed.
- [x] **4. Reciprocal rank fusion** — Verified c=60 with one-based hand calculations, duplicates, ties, empty paths, model failure and concurrent replacement. The focused suite passed 37 tests with one live case skipped. Five real probes used a depth of 10 per list. D20 and D45 found both passages while D16 still missed one.
- [x] **5. Local reranking** — Verified both artifact hashes and executed the real int8 model on six queries. D16 recovered both passages at ranks 1 and 2. All 16 targeted tests passed including missing files, invalid scores and provider failures. Model files stay outside Git.
- [x] **6. Comparative measurements** — Measured 876 requests including warmups and depth diagnostics with no errors or fallbacks. Dense, Keyword, RRF and reranked RRF achieved Recall@5 of 0.9886, 0.6818, 0.8864 and 1.0000. The offline ranking table and summaries matched byte for byte. All 13 evaluation tests passed. See docs/RETRIEVAL_RESULTS.md.
- [x] **7. Runtime selection and handoff** — Kept Dense under the frozen rule. Search, questions and streams share filters, rollback and fallback reporting. Migration 0008 preserves earlier history and scoped retries. The default suite passed 162 tests and skipped three live cases. All 165 passed with real models enabled. Verified 24 stream tests, a live four-route API check and the desktop and mobile reader with real citations, disconnects and retries. See docs/RETRIEVAL_RESULTS.md for reproduction and limitations.

# Phase 3 — Interactive reading

**Status:** 7 of 7 units complete.

- [x] **1. Collections and conversations** — Migration 0007 preserved existing versions in Library. Two collections with the same guide filename produced 26 and 49 seconds with live Ollama. An empty third collection returned no evidence. Search, history, immutable snapshots and duplicate uploads passed. The default suite passed 101 tests with three live tests skipped.
- [x] **2. Reading workspace** — The Next.js production build and TypeScript checks passed. Playwright used the real collection API to create, switch and reopen collections. Checked keyboard focus, a 375 px drawer, a synthetic long filename and recovery from a simulated connection failure.
- [x] **3. Upload and processing progress** — Playwright restored a queued PDF after reload, rejected corrupt DOCX, dropped a TXT and verified two chunks on repeat. A real Celery worker with an offline model failed the update and retained v1. Retry with Ollama published v2 with two chunks. Deleting only the PDF preserved the TXT. Default tests passed 104 with three live checks skipped.
- [x] **4. Verified answer stream** — The synchronous and streamed paths share citation and version checks. The default suite passed 111 tests with three live tests skipped. All 22 client stream tests passed. Closing the real proxy stream during generation left an interrupted record. A new question returned 20 seconds and one verified Finch citation with Ollama.
- [x] **5. Conversation history and recovery** — Playwright verified history after reload, one request on rapid Enter, stop, thread switching and retry after simulated EOF. Live local models compared Finch at 20 seconds and Heron at 90 seconds. The unsupported refund question returned insufficient evidence. The production build and 22 stream tests passed.
- [x] **6. Original passage navigation** — The default suite passed 114 tests with three live tests skipped. Live Finch and Heron citations both opened line 5 of their own version after a Chinese comparison. Browser fixtures covered all four locators, missing originals, deleted references, literal markup and mobile focus. The API tests checked page boundaries and prior versions.
- [x] **7. Browser acceptance** — Playwright ran the production UI with real Ollama, PostgreSQL, MinIO, Redis and Celery on desktop and mobile Chrome viewports. Both restored the Chinese comparison after reload and a collection switch. Finch cited 20 seconds on PDF page 2. Heron cited 90 seconds at Replay buffer, DOCX block 3. Each recovered from one induced disconnect without pending API requests or console errors. Verified six local screenshots, 118 backend tests including the three live cases and 24 client stream tests. See the README for reproduction.

**Stream completion fix.** The client waits for EOF after the final validated event and rejects a second terminal event. All 24 stream tests passed. Desktop and mobile Chrome each recorded one intentional disconnect and no aborted successful answers.

**Cleanup recovery fix.** The API restores all pending file cleanups in the selected collection after restart. A simulated object storage failure and a browser fixture verified retrying only one of two deletions. The default suite passed 115 tests with three live checks skipped. The production browser checks passed.

**Reading position and focus fix.** Production Playwright checks confirmed that a delayed response preserves the reader’s scroll position and keyboard focus. A new question follows the latest turn and Escape restores the mobile library button.

**Source section fix.** The reader displays changes of section within the surrounding passages. A Playwright fixture reproduced a missing DOCX heading and verified its location before the adjacent text. The production build and browser suite passed.

# Phase 2 — Document processing

**Status:** 7 of 7 units complete.

- [x] **1. Versioned sources** — Preserve legacy IDs and make updates explicit. Empty and legacy databases upgraded without schema drift. Live Finch answers changed from 20 to 47 seconds while the first citation still returned 20.
- [x] **2. Private storage** — Store original bytes with per-version object keys. Signed reads matched both versions. Anonymous GET returned 403. A failed connection preserved the active source and re-upload succeeded.
- [x] **3. PDF** — Extract text and identify pages that need OCR. Two physical pages preserved 15 and 65 seconds separately. Mixed files reported missing pages and all-empty files stayed unindexed.
- [x] **4. DOCX** — Preserve heading paths and body order. Verified repeated headings, mixed paragraph and table order, merged cells, bilingual text, 800-character splits and version-specific block citations.
- [x] **5. Background imports** — Track recoverable Redis and Celery jobs in PostgreSQL. A killed Celery process left two persisted chunks. A replacement reused both IDs and duplicate delivery did not add vectors. A Compose worker also indexed Finch with real Ollama.
- [x] **6. Publication and deletion** — Prevent stale work from changing current results. Concurrent publication and deletion beat a stalled job. Retried broker dispatch and object cleanup after connection failures. Deleted links returned HTTP 410 and re-uploaded bytes received a new ID.
- [x] **7. Lifecycle** — Reproduce updates, failures, retries and historical lookups with real services. The live lifecycle returned 24 seconds before and during failure and 58 after retry. Both PDF links returned 410 after deletion. The DOCX block and Markdown line remained searchable.

**Follow-up fix.** Recheck every retrieved version before returning a generated answer. Both concurrent update and deletion reproduced stale drafts before the fix. Both now return HTTP 409 without citations. The final default suite passed 84 tests with three live tests skipped. All 87 passed with real models enabled.

**Format identity fix.** TXT and Markdown now have separate version keys. The original synchronous version, legacy version and failed-job cases all reproduced before the fix and passed afterward. The default suite passed 87 tests and skipped three live tests.

**Interrupted upload fix.** Migration 0006 tracks pending original files. Real API subprocesses exited after successful MinIO writes during a first background submission and a synchronous update. Restart removed only the unfinished file in each case. Retrying twice kept one copy per version. Deleting the isolated examples left zero objects. The crash probes used model and broker doubles. The default suite passed 94 tests with three live tests skipped. All 97 passed with real model tests enabled.

# Phase 1 — Minimal local RAG

**Status:** 7 of 7 units complete.

Work in order, one independently verified unit at a time. Follow [AGENTS.md](AGENTS.md) and the [roadmap](docs/ROADMAP.md). Each unit includes its own tests and any documentation needed to repeat them.

- [x] **1. API** — Start FastAPI on loopback. Verify startup and a health request without requiring a database or model.
- [x] **2. Database** — Set up PostgreSQL and pgvector. Apply the schema to an empty database and test persistence and retrieval of document and passage records.
- [x] **3. Chunking** — Ingest plain text and Markdown. Test paragraph boundaries, stable source references, empty input and long passages. Check that each chunk maps back to the original text.
- [x] **4. Vector retrieval** — Generate real local embeddings, store them in pgvector and retrieve ranked passages. Verify that Chinese and English queries find the expected English paragraph in a small corpus.
- [x] **5. Cited answers** — Generate answers from retrieved evidence. Check each claim against its cited paragraph, preserve both sides of version conflicts and state evidence gaps. Test that instructions inside documents are treated as data.
- [x] **6. End-to-end verification** — Run the local API from a clean database with multiple original English manuals and real models. Demonstrate bilingual questions, traceable citations, conflicting versions and an unsupported question without paid services.
- [x] **7. CI and reproducibility** — Run repeatable baseline checks in CI. Verify the local setup and demo instructions from a fresh checkout. Clearly identify which checks use real models and which use test doubles. Full-stack delivery belongs to Phase 7.
