# Atlas AI

Ask a question in Chinese or English and check each cited passage against the original file. This local FastAPI service runs retrieval-augmented generation (RAG) on a local machine. It accepts DOCX, text PDFs, UTF-8 Markdown and plain text. The [Finch](examples/finch.md) and [Heron](examples/heron.md) manuals are original examples with different replay limits.

After [preparing the local models](#prepare-the-two-local-models), use [the browser walkthrough](#verify-the-reader-in-chrome) to try the complete reader. Run `make lifecycle` for the document processing checks. See the [document API reference](docs/DOCUMENT_API.md) for requests, job states, citations and recovery.

## Retrieval experiments

Dense remains the default for the local reader. Keyword put all nine identifier questions first, but found only one of seven cross-language passages in the first five. Reranking recovered the one missing comparison passage at an additional 68.23 ms p95. See the [development results and decision](docs/RETRIEVAL_RESULTS.md) for per-question rankings, limits and failure cases.

After [preparing the local models](#prepare-the-two-local-models) and running [the optional reranker setup](docs/RETRIEVAL.md#optional-local-reranking), run `make benchmark` for the full comparison. To recompute the table from the committed run without inference, use `uv run --locked python -m experiments.report experiments/results`. The generated files go in `.cache/atlas-dev/`.

Before upgrading a Phase 3 or Phase 4 library, follow the [explicit owner migration](docs/ACCESS.md#upgrade-from-a-personal-library) and restart the API and worker. Rebuild the production reader before restarting it. Migration 0008 adds optional retrieval metadata to history. The [API examples](docs/READING_API.md#retrieval-options) show how to choose a strategy and inspect fallback.

## Independent evaluation

The [Phase 6 report](docs/EVALUATION_REPORT.md) is provisional. The independent questions await human review. Use `make evaluation-report` to verify the recorded smoke run offline. The report explains how to run a new local experiment and how to review the evidence.

## Local accounts

Follow [the ownership and account instructions](docs/ACCESS.md) before upgrading a library. See the [permission regression report](docs/PERMISSION_CHECKS.md) for tested boundaries and limitations. Existing data needs an explicit owner at migration. A new empty installation needs a local operator to run `uv run --locked python -m scripts.account local-steward --personal-owner` after `make migrate`. Never provision the test accounts against a real library.

## Local reading workspace

Install Node.js 20.9 or newer and npm. After the [API setup](#set-up-a-fresh-checkout) and migration, keep `make serve` running and run `make web-setup` once. Start `make web-dev` for development or run `make web-build` followed by `make web` for the production build. Open [the workspace](http://127.0.0.1:3000). Both commands bind to loopback. Export the same `ATLAS_PORT` in both terminals when overriding the API port. Set `PORT` in the web terminal to change the Next.js port.

Sign in and choose **工作区** in the library panel. Use the plus beside it to create a workspace. An owner can open **成员管理** to assign an existing local username, change its role or remove it. Open **文档权限** on a file and check **限制访问** to specify who else can read or edit it. The owner's access is implicit. **只读成员** can ask questions and review sources but cannot edit the library. The personal setup uses this same login.

Run `make team-check` with the local models ready for a disposable two-session walkthrough. It exercises real sign-in, two different Finch manuals, grants, role changes, live removal and logout. The check provisions its own temporary accounts and opens no public listener.

The [reading API](docs/READING_API.md) uses collections as filters within the selected workspace. Choose a collection or use **+** to create one. On small screens the library opens in a drawer. Run `make web-check` after starting the local database services to exercise Chrome through Playwright against a fresh isolated API. The check uses installed Google Chrome by default. To use bundled Chromium, run `cd web && npx playwright install chromium` and set `ATLAS_BROWSER=chromium` when running the check from the repository root.

### Upload and update

Keep `make worker` and `make models` running alongside the API. Choose **上传文档** or drop files on the upload area. Transfer percentages come from browser upload events. Once the API accepts the file, the reader shows the actual queue and worker stages. Reloading or switching collections fetches current jobs. A damaged file needs a corrected copy. For a temporary outage restore the service, then choose **重试**.

Use **更新版本** on the original document to move its history forward. The previous version stays searchable until the new one is ready. Confirming **删除文档** removes that document and all its versions. If cleanup remains pending, restore MinIO and retry cleanup.

Run `make upload-check` with the local services and model weights available to verify upload and recovery against real workers in an isolated library. No personal files are used.

### Ask and resume

Type a question in the center and press Enter to send. Shift+Enter inserts a line break. Each question retrieves from the selected collection independently. The workspace shows retrieval and generation progress, then displays the verified answer with its numbered sources. **停止生成** stops waiting and requests cancellation. A finished result wins if the server has already committed it. On interruption the reader checks history before offering **重试**.

Use **新建对话** to start a separate conversation or **历史对话** to reopen one. Reloading remembers the selected collection and its last conversation on this browser. The API stores questions, answers and citation snapshots in local PostgreSQL. Stored excerpts remain in the database. The reader hides a conversation when an input document becomes inaccessible.

Select a numbered marker to open the original passage on the right or in a dedicated mobile view. Use the arrows to move between sources for that answer. **返回对话** restores focus to the original control. Downloading the original requests only that version. If it is gone, the reader reports this explicitly.

### Verify the reader in Chrome

Complete the [Python setup](#set-up-a-fresh-checkout) and install the two local Ollama models, Node.js and Chrome. Run these commands from the repository root.

```sh
make web-setup
make reader-check
```

The check builds the production reader and starts Compose, a temporary migrated database, a dedicated Celery worker, a loopback API and Next.js. It starts Ollama if needed. No separate worker or interactive server is required. The check leaves Compose running. Use `make stop` when finished.

Playwright opens desktop (1440 × 900) and touch-enabled mobile (390 × 844) Chrome viewports. Each starts with an empty collection and uploads two English manuals generated in memory from the original examples. It waits for indexing, asks “请分别说明 Finch Recorder 和 Heron Recorder 按 Replay 时各保存多少秒视频。” and follows both verified citations.

| Manual | Expected answer | Location in version 1 |
| --- | --- | --- |
| Finch Recorder.pdf | 20 seconds | Physical page 2, highlighted text layer excerpt |
| Heron Recorder.docx | 90 seconds | Heron Recorder / Replay buffer, paragraph block 3 |

The check returns to the conversation, reloads, switches to an empty collection and back, then cuts one real response after the first retrieval event. It clicks **重试** and requires a second verified comparison. Only this deliberate disconnect may fail. Both views must finish with no pending API requests, uncaught exceptions or console errors. The mobile run emulates a viewport in Chrome.

The six local screenshots in `output/playwright/` use the prefixes `desktop-` and `mobile-` with `chat.png`, `finch.png` and `heron.png`. Each rerun replaces these images. They stay outside Git. For a manual check, start the [workspace](#local-reading-workspace) and worker, create a collection and upload [Finch](examples/finch.md) and [Heron](examples/heron.md). Ask the same question. Both Markdown citations should open line 5 of their respective files.

## How it works

```mermaid
flowchart LR
    U[Local Next.js reader or API client] -->|Upload DOCX, PDF, TXT or Markdown| I[FastAPI importer]
    I -->|Paragraphs and source locations| D[(PostgreSQL 16 + pgvector)]
    I -->|Original bytes| M[(MinIO)]
    I -->|Background job ID| Q[(Redis)]
    Q --> W[Celery worker]
    W -->|Fetch original| M
    W -->|Embed chunks| E
    W -->|Progress and passages| D
    I -->|Passages| E[Local Qwen3 Embedding]
    E -->|1024 dimensions per passage| D
    U -->|Search or ask| R[FastAPI retriever]
    R <-->|Question and vector| E
    R <-->|Exact cosine search and ranked chunks| D
    R -->|Search results| U
    R -->|Question and numbered evidence| L[Local Qwen3 Instruct]
    L -->|Claims and quotes| V[Citation checks]
    R -->|Retrieved source records| V
    V -->|Answer and original excerpts| U
```

The API runs on the host. Docker Compose runs PostgreSQL with pgvector 0.8.1, a private MinIO instance and Redis. SQLAlchemy manages records and Alembic manages schema changes. Ollama runs both models on loopback. No paid API or personal keys are needed.

## Set up a fresh checkout

Use Python 3.12, Make, Docker with Compose v2 and a running Docker engine. Run commands from the repository root. If uv 0.14.0 is already on your PATH, skip the first four commands. Otherwise install it locally so Make can find it in every terminal.

```sh
python3.12 -m venv .cache/tools
.cache/tools/bin/python -m pip --isolated install --disable-pip-version-check uv==0.14.0
mkdir -p .cache/bin
ln -s ../tools/bin/uv .cache/bin/uv
make setup
make db
make migrate
make lint
make test
```

`make setup` installs [locked dependencies](uv.lock) into `.venv`. The default Compose project is `atlas-ai`. For a second isolated checkout, set a unique `COMPOSE_PROJECT_NAME` and unused `ATLAS_DB_PORT`, `ATLAS_MINIO_PORT` and `ATLAS_REDIS_PORT` values before starting Compose. Keep the same settings in each terminal, including when stopping. Compose creates the database `atlas`. Only use this instance for local development. The database login in [compose.yaml](compose.yaml) is a public development default.

### Prepare the two local models

Install the [Ollama CLI](https://ollama.com/download) on your PATH. If you already have a local Ollama server using the right port and models, reuse it. Otherwise start it in one terminal and leave it running.

```sh
make models
```

In a second terminal, pull the public weights once. The following commands target the default loopback port. Use the same port as the server if you changed it.

```sh
export OLLAMA_HOST=127.0.0.1:11434
ollama pull qwen3-embedding:0.6b
ollama pull qwen3:4b-instruct
ollama list
```

The reference run used Ollama 0.40.25. The following digests identify the weights used for the examples. Tags can change. Compare the digests printed by the demo when reproducing results.

| Role | Tag | SHA-256 |
| --- | --- | --- |
| Embedding | `qwen3-embedding:0.6b` | `ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d` |
| Generation | `qwen3:4b-instruct` | `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0` |

When `.cache/bin/ollama` exists, the launcher uses it with `.cache/runtime/models` as its store. For that setup, use `.cache/bin/ollama` for the CLI commands above. A server started by the project sets `OLLAMA_NO_CLOUD=1`.

## Verify the document lifecycle

```sh
make lifecycle
```

After setup and model preparation, this command starts the local Compose services, an isolated API and separate Celery processes. It reuses or starts loopback Ollama. It requires no pre-existing worker. It generates an original PDF and DOCX in memory, reads the original [Finch manual](examples/finch.md) and checks that all three originals download byte for byte. The demo uses a temporary database, a dedicated Redis queue and a private object prefix. It deletes only its own Skylark example. Run `make stop` to stop Compose afterward.

The update deliberately gives one worker a non-listening model port. Its real HTTP calls fail while the API can still answer questions. After two automatic retries, a replacement worker with the correct port processes a manual retry of the same job. The command verifies the answers, active hit IDs, historical excerpts and deletion responses. Expect `Lifecycle checks passed.` at the end.

### Observed with the reference models

| Step | Verified result |
| --- | --- |
| Import and repeat | Two Skylark PDF passages. The repeated bytes preserved both the version and job. |
| Ask about Replay | 24 seconds, physical page 2, chunk 2. |
| Failed update | Three failed attempts. The candidate had two stored chunks. Only the two original chunks were active. The answer stayed at 24 seconds. |
| Retry and publish | Attempt four completed. Two active chunks, IDs 6 and 7. The answer changed to 58 seconds on physical page 2. |
| Resolve history | `/documents/1/versions/1/chunks/2` still returned the 24-second source. |
| Delete the example | Both version-specific citations and both original files returned 410. No Skylark hit remained. Robin and Finch remained searchable. |

For “Skylark Recorder 的 Replay 缓冲区能保存多少秒视频？”, the final answer was “Skylark Recorder 的 Replay 缓冲区能保存 58 秒视频。 [1]”. The original second page says “Skylark Recorder stores 58 seconds of video in its Replay buffer.” In the DOCX, the 73-report answer cited `Robin Console / Offline storage`, block 3. The Finch answer cited line 5 and gave 20 seconds. These locations and numbers match the generated source documents and the Markdown original. IDs and wording can differ between runs.

## Run the bilingual Markdown demo

```sh
make demo
```

The demo starts the Compose services and reuses a local Ollama server or starts one temporarily. It uses real HTTP requests to a temporary API on loopback. It prints the questions, ranking, answers, locations and source text. Expect `Demo checks passed.` on success. The demo stops its own API and any model server it started. It leaves the Compose services running.

**Automated checks** cover importing both manuals twice, stable IDs, persistence across a fresh API process, a single-product question, a two-product comparison with separate evidence, an unsupported refund question and a changed fact. Each cited passage must match the retrieved chunk and the source lines. Tests and demos migrate uniquely named databases and remove only the ones they created.

**Manual review** of the English originals confirmed 20 seconds on line 5 of Finch and 90 seconds on line 5 of Heron. Neither manual specifies refunds. A second demo database with only the Finch duration changed to 47 seconds yielded a 47-second answer.

## Run the API

Keep Ollama running for the model tests and interactive requests. In another terminal run the following commands.

```sh
make db
make migrate
make test-real
make serve
```

Use a separate terminal to try the API. The health check returns `{"status":"ok","service":"atlas-ai"}` even without a database or models. Readiness checks access to the migrated tables. Interactive API documentation is available at [localhost](http://127.0.0.1:8000/docs).

```sh
api=http://127.0.0.1:8000
curl -fsS "$api/health"
curl -fsS "$api/ready"
# Keep this shell open for the remaining examples. Use a private temporary jar.
umask 077
jar=$(mktemp)
uv run --locked python -c 'import getpass,json; print(json.dumps(dict(username="local-steward", password=getpass.getpass())))' | curl -fsS -c "$jar" -H 'X-Atlas-CSRF: 1' -H 'Content-Type: application/json' --data-binary @- "$api/auth/login"
atlas_request() { curl -fsS -b "$jar" -H 'X-Atlas-CSRF: 1' "$@"; }
atlas_request -F file=@examples/finch.md "$api/documents"
atlas_request -F file=@examples/heron.md "$api/documents"
atlas_request "$api/documents"
atlas_request "$api/documents/1/chunks"
atlas_request "$api/search" -H 'Content-Type: application/json' \
  -d '{"query":"请分别说明 Finch Recorder 和 Heron Recorder 按 Replay 时各保存多少秒视频。","top_k":2}'
atlas_request "$api/ask" -H 'Content-Type: application/json' \
  -d '{"question":"请分别说明 Finch Recorder 和 Heron Recorder 按 Replay 时各保存多少秒视频。"}'
```

The example assumes an empty database before the two uploads. Substitute the returned document ID for `1` when needed. The first two search hits in the reference run scored 0.83215 and 0.80150. The Phase 1 response below shows the original fields. Current citations also include `version_id`, `page` and `block`. IDs, wording and scores may vary.

```json
{
  "status": "answered",
  "answer": "Finch Recorder 在按 Replay 时保存 20 秒视频。 [1]\nHeron Recorder 在按 Replay 时保存 90 秒视频。 [2]",
  "citations": [
    {
      "source_id": 1,
      "document_id": 1,
      "chunk_id": 1,
      "filename": "finch.md",
      "section": "Finch Recorder / Replay buffer",
      "line_start": 5,
      "line_end": 5,
      "excerpt": "Finch Recorder saves the last 20 seconds of video when you press Replay."
    },
    {
      "source_id": 2,
      "document_id": 2,
      "chunk_id": 3,
      "filename": "heron.md",
      "section": "Heron Recorder / Replay buffer",
      "line_start": 5,
      "line_end": 5,
      "excerpt": "Heron Recorder saves the last 90 seconds of video when you press Replay."
    }
  ]
}
```

Try a question the manuals leave unanswered.

```sh
atlas_request "$api/ask" -H 'Content-Type: application/json' \
  -d '{"question":"Finch Recorder 的退款期限是多少天？"}'
```

```json
{"status":"insufficient_evidence","answer":"现有资料未说明这一点。","citations":[]}
```

When finished with all examples run `atlas_request -X POST "$api/auth/logout"` and remove the temporary cookie jar. Stop `make serve` with Ctrl+C. Stop `make models` with Ctrl+C if you started it. Run `make stop` to stop the local Compose services and keep their named volumes. Use `make db` to restart it.

## Configuration and limits

Export variables in the shell or use an untracked `.env` at the repository root. Defaults are in [.env.example](.env.example). The API disables HTTP access logs.

| Variable | Default | Meaning |
| --- | --- | --- |
| `ATLAS_PORT` | 8000 | API loopback port |
| `ATLAS_RETRIEVAL_STRATEGY` | dense | Default for search, questions and conversations. Choose dense, keyword, rrf or rerank. |
| `ATLAS_FORCE_DENSE` | false | Override all new retrieval requests with Dense when true. |
| `ATLAS_LOG_LEVEL` | INFO | INFO, WARNING or ERROR |
| `ATLAS_REDIS_PORT` | 16379 | Redis loopback port |
| `ATLAS_MINIO_PORT` | 19000 | MinIO loopback port |
| `ATLAS_DB_PORT` | 55432 | Compose and API database port on loopback |
| `ATLAS_DB_NAME` | atlas | Existing application database. Changing this value does not create a database. |
| `ATLAS_OLLAMA_PORT` | 11434 | Loopback model server port |
| `ATLAS_MODEL_TIMEOUT` | 120 | Model request timeout in seconds, up to 600 |
| `ATLAS_EMBEDDING_MODEL` | qwen3-embedding:0.6b | Tagged embedding model with 1,024 dimensions |
| `ATLAS_CHAT_MODEL` | qwen3:4b-instruct | Supported generation tag |

- **Import.** Send a multipart `file` up to 1 MiB with a plain `.docx`, `.pdf`, `.md` or `.txt` filename. Within one collection the same filename and SHA-256 of the original bytes reuse IDs. A different name or changed bytes create another searchable document once indexed. A replacement must target an existing document explicitly.
- **Source locations.** The importer normalizes newlines, uses Markdown ATX headings as a section path and separates paragraphs at blank lines. Long paragraphs split every 800 Unicode code points with zero overlap. Lines and positions start at one. A long line may span several chunks. Each document allows 4,096 passages and section paths up to 1,024 characters.
- **Search.** Only fully indexed documents participate. Dense ranks by exact pgvector cosine distance and scores with one minus that distance. [Retrieval paths](docs/RETRIEVAL.md) share a stable ordering by filename, digest, position and chunk ID for ties. Compare scores only within a strategy. Both query endpoints accept up to 800 characters and `top_k` from 1 to 10, default 5. Similarity alone does not establish support for an answer.
- **Answers.** The model receives numbered passages as untrusted evidence and has no tools. The API checks that IDs belong to this retrieval, that quotes occur in their passages and that numeric tokens occur in the quotes. It attaches the stored excerpt and location. Use `chunk_id` to locate a passage. Each answer has its own `source_id` numbering. These checks cannot prove entailment or prevent every prompt injection. Read the cited text before relying on the answer.
- **Scope.** Use only on a trusted local machine. Sign in with a provisioned account. Choose synchronous uploads or background imports. The browser workspace runs on loopback.

## Tests and CI

| Command | What runs |
| --- | --- |
| `make lint` | Ruff lint and format checks |
| `make test` | pytest with real MinIO, PostgreSQL and pgvector, model doubles and three live tests skipped |
| `make permission-check` | Disposable workspace and account matrix, SQL candidates, model inputs, source access, history, workers and log markers |
| `npm --prefix web run test:auth` | Account guard, CSRF, cookie forwarding and stale request cancellation |
| `make team-check` | Two isolated Chrome sessions with local models, workspace switches, role changes, document grants, revocation and logout |
| `make test-real` | The same suite plus live bilingual ranking, grounded generation and the full document lifecycle with Ollama already running |
| `make lifecycle` | Real-model PDF, DOCX and Markdown imports, failed update, retry, version switch, deletion and history checks |
| `make demo` | Separate real-model HTTP scenario with an API restart and source checks |
| `npm --prefix web run test:stream` | UTF-8 and SSE framing, validation, cancellation, timeout and disconnects |
| `make web-check` | Production build, TypeScript, Playwright with a real local API and targeted fixtures for errors, races and source rendering |
| `make upload-check` | Real browser uploads, worker outage, version retry and deletion in a temporary library |
| `make reader-check` | Production UI on two Chrome viewports with real storage, queue, worker and models, plus one induced disconnect per viewport |

[GitHub Actions](.github/workflows/ci.yml) runs on pushes and pull requests. Each runner installs the locked environment, checks style, starts temporary PostgreSQL, MinIO and Redis services, applies migrations, checks schema drift with `uv run --locked alembic check` and runs the default suite including the permission matrix. Node runs the reader authentication and stream protocol tests. Chrome and live model checks run locally. If using the project-local uv installation, prefix the Alembic command with `.cache/bin/`.

In a live retrieval test, “离线时能保存多少条消息？” ranked the English passages in `messages.md` (0.82753), `drafts.md` (0.59916) and `screen.md` (0.39817) in that order. These measurements describe this small fixture only.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Port in use or readiness returns 503 | Check `docker compose ps`, align the loopback ports and run `make db` followed by `make migrate`. Readiness does not test Ollama. |
| Upload failed during indexing | Check the model service and `GET /documents`. Resend the same file or call `POST /documents/{id}/index`. Pending and failed documents stay out of search. |
| `empty_library` or `insufficient_evidence` | The first indicates no searchable passages. The second indicates no matching passages or no supported claims. Both return an empty citation list. |
| HTTP 409 with `source_changed` | A retrieved version was replaced or deleted during generation. Ask again to retrieve current sources. |
| HTTP 409 with model mismatch | The embedding tag or digest differs from the indexed model. Restore the original weights or use an isolated empty database. A different vector dimension needs a schema change. |
| HTTP 502 | The model returned invalid vectors, malformed output or unverifiable references. Check the model tags and retry. The API withholds invalid answers. |
| Model HTTP 503 or 504 | Verify the loopback port and installed tags with `ollama list`. For a slow cold start, increase `ATLAS_MODEL_TIMEOUT` and restart the API. |

See the [roadmap](docs/ROADMAP.md), [Phase 1 to 3 checklists](TASKS.md) and [development rules](AGENTS.md).

## Document versions

An independent `POST /documents` uses the collection, original filename and byte fingerprint as its deduplication key. Two different files with the same name create independent documents. To update a specific document, send the multipart file to `POST /documents/{id}/versions`. The version identity combines the document ID, SHA-256 of the input bytes, format and processing revision. TXT and Markdown use different readers. Legacy text versions retain their IDs and use the stored filename to identify the original format. Replaying a successful request returns that version without reactivating a superseded one.

`GET /documents/{id}/versions` lists versions in order. The existing chunks route, search and answers use the active version. To resolve a citation later, use `GET /documents/{document_id}/versions/{version_id}/chunks/{chunk_id}`. All three IDs must match. Source records carry a line range, a physical page or a block number. A missing locator field is null.

Migration 0002 preserves existing document IDs, chunk IDs, text, line ranges and vectors as version 1. Indexed documents become active. Failed and pending records remain available for retry. Use `make migrate` before running the new API.

## Original files

`make db` creates local MinIO settings once in the ignored file `.cache/local-minio.env` with owner-only access. Keep that file with this checkout. Run API and test commands from the same project root. The console is disabled and only loopback can reach the object service. The bucket has no anonymous read policy. The local API can read originals, so do not expose the API to other users.

Each new version stores its original bytes using internal database, document and version identifiers and the input digest. A filename never becomes a storage path. Use `GET /documents/{document_id}/versions/{version_id}/file` for a checksum-verified download. Older imports without a retained original return 410. A failed write returns 503 and rolls back the new record. Check `docker compose ps`, run `make db` and resend the same upload.

Run `make migrate` to apply migration 0006 before starting the API. For each new version the API records the object key in PostgreSQL before writing to MinIO. Committing the version clears this record in the same transaction. After an interruption, restart the API or retry the upload. Recovery skips active writes and committed versions. If MinIO is offline the record stays available for another attempt.

The input limit is 1 MiB. Archive checks reject encrypted content, duplicate names, unsafe paths, invalid packages, more than 1,024 entries and more than 32 MiB expanded. Archive validation has a five-second budget. A format must also have a supported text extractor to be imported.

## Text PDFs

PyMuPDF reads one physical page at a time, starting at 1. A printed page label is ordinary content. Each chunk stays on its original page, including when a long page splits into multiple 800-character excerpts. The citation includes `page` and `version_id` and has no line numbers. Compare the text to that physical page in the versioned original file.

`ocr_pages` lists physical pages without extractable text, including blank pages. Mixed files retain their page gaps. A synchronous upload with no extractable text returns HTTP 422 with `needs_ocr` and the affected pages. OCR is outside this phase. Split PDFs longer than 500 pages and re-export damaged or encrypted documents. The reader subprocess has a 15-second wall-clock budget. Text ordering in complex layouts depends on the PDF text layer.

## Word documents

The DOCX reader uses python-docx in document order. Heading 1 through Heading 9 build the section path. Every main-body paragraph, including headings and empty paragraphs, counts toward the 1-based `block` number. Each table row counts as one block in place. Nonempty cell values are separated by ` | `. A merged cell contributes text only at its first occurrence. Nested tables require flattening before import.

Long blocks split at 800 Unicode code points and keep the same block number. Repeated headings can share a path. Use the version and block number together, then compare the chunk excerpt with the original paragraph or table row. DOCX citations have null page and line fields. Headers, footers, floating text boxes, tracked changes and images are outside the supported body traversal. Save legacy Word formats as standard macro-free DOCX.

## Background imports

`make db` starts PostgreSQL, MinIO and Redis. Run `make migrate`, then keep `make models`, `make serve` and `make worker` in separate terminals. On Docker Desktop you can run the worker with `docker compose --profile worker up -d --build worker`. That worker uses the Compose network for storage and the broker, and `host.docker.internal` for the host model. Use the host worker if that address cannot reach loopback. Keep the model bound to the local machine. Stop the foreground worker with Ctrl+C before running `make stop`.

The synchronous endpoints stay available. To submit a background job, use the following commands, substituting the actual document and job IDs. The second upload example targets an existing document.

```sh
api=http://127.0.0.1:8000
atlas_request -F file=@examples/finch.md "$api/imports"
atlas_request -F file=@examples/finch.md "$api/imports?document_id=1"
atlas_request "$api/imports/1"
atlas_request -X POST "$api/imports/1/retry"
```

HTTP 202 identifies a persisted job. Read `status`, `step`, `attempts`, `chunk_count`, `retryable`, `error` and `ocr_pages` from its progress endpoint. PostgreSQL tracks queued, processing, ready and failed jobs. Redis carries only the job ID on a queue named after the database. A version has one job. Resubmitting the same input finds that job. The worker commits a complete chunk set before embedding. A database lock excludes simultaneous deliveries and is released when the worker disconnects.

For temporary object or model errors, two automatic retries use delays of 2 and 4 seconds. After a crash, start a replacement worker and retry the original job. A live owner keeps its work. A completed job returns its existing result. Retry a dispatch failure after restoring Redis. Correct malformed files and submit changed bytes as a new version. Use the job endpoint for pending background work.

`make test` interrupts a real isolated Celery process after chunk persistence and verifies recovery and duplicate delivery. The interruption test controls timing through a loopback model double. It runs real PostgreSQL, Redis and MinIO.

## Publication and deletion

Submitting a revision allocates its number under a document lock. It leaves existing results searchable while the worker reads, parses and embeds the new bytes. Publication checks the document again inside a short write transaction. Only the newest submitted revision may advance the active pointer. The transaction saves all vectors and changes the pointer together. An older job finishing late reports `step=superseded`. Its passages never replace the newer submission. If the newest revision fails, retry it or submit corrected content. The previously published revision remains active.

`DELETE /documents/{id}` affects the whole version chain. It clears the active pointer, cancels outstanding jobs, removes stored passages and vectors, and marks the document deleted in one transaction. Then it removes the original objects from MinIO. Each DELETE also checks the exact document prefix for leftovers from older uploads, including on previously deleted documents. Recovery cannot identify pre-0006 uploads that never obtained a committed document ID. The database retains tombstone metadata including IDs, filenames and fingerprints. Historical lookups return HTTP 410 for that document. Re-uploading the original file creates a new ID. Late deliveries cannot republish a deleted version.

A response of `{"status":"deleted","cleanup_pending":true}` means the sources are inaccessible but original bytes may still exist in storage. Restore MinIO and repeat the same DELETE until `cleanup_pending` is false. A broker outage leaves a job with `step=dispatch`. Restore Redis and call the import retry endpoint. Neither recovery requires editing database rows.
