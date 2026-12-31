# Atlas AI

Which recorder saves more video when you press Replay? Ask Atlas in English or Chinese, then open the citations to check each answer against the manual.

**[Live Demo](https://atlas-ai-reader.vercel.app/)** · [View Code](https://github.com/FRANCOIS128/atlas-ai/tree/codex/public-web-demo) · [Run locally](#try-it-locally)

Select **Which version has a longer replay buffer, and by how much?** Open both citations to check the numbers. Finch R1 saves 20 seconds and R2 saves 47, a difference of 27 seconds. Then try the refund question to see how Atlas handles missing information.

The public demo uses four read-only manuals, BM25 search and Qwen2.5 0.5B. It has a request limit and may take a few seconds to start. Use sample questions and keep private information out.

## Local reader

This branch contains the full local application. It uses Next.js, FastAPI, PostgreSQL with pgvector and Ollama. You can import documents, control access and return to the version cited in a conversation while you still have permission to read it.

![The local reader shows both Finch replay limits and the highlighted English source for one edition.](docs/images/atlas-reader.png)

## Try it locally

With Python 3.12, uv 0.14.0, Make, Docker Desktop and [both local Ollama models](#prepare-the-two-local-models) ready, run these commands at the repository root. Choose a demo name unused by other checkouts, including stopped projects.

```sh
export ATLAS_DEMO_NAME=finch7
make setup
make showcase
```

Choose two different demo passwords of at least 12 characters. Open [Atlas at 127.0.0.1:33177](http://127.0.0.1:33177), sign in as `demo-owner`, then select **历史对话 → Replay across editions**. Use **新建对话** for a fresh answer. Keep the terminal's settings for `make showcase-stop`. Stopping preserves the demo.

> **Question**　请分别说明 Finch Recorder R1 和 R2 按 Replay 时各保存多少秒视频。
>
> **Answer**　Finch Recorder R1 按 Replay 时保存 20 秒视频。 [1]
>
> Finch Recorder R2 按 Replay 时保存 47 秒视频。 [2]

Click the numbered sources. [The first manual](examples/finch-r1.md#L5) says “Finch Recorder R1 saves the last 20 seconds of video when you press Replay.” [The second](examples/finch-r2.md#L5) specifies 47 seconds. Both are on line 5. The editions coexist as separate documents. Asking about a refund period returns insufficient evidence. Try the [90-second walkthrough](docs/LIVE_DEMO.md) or the [repeatable restart and access check](docs/SHOWCASE.md).

**Local retrieval.** On the [Phase 4 development set](docs/RETRIEVAL_RESULTS.md), dense search reached 98.86% macro Recall@5 and 0.9508 MRR@5 on 44 answerable questions. Reranking recovered one extra passage but added 68 ms to p95 retrieval time. Dense search remained the default. These scores measure retrieval in the local application. The [Phase 6 report](docs/EVALUATION_REPORT.md) is provisional. Its independent labels await human review. A retrieved passage can still lead to a rejected answer, and a matching citation cannot establish that the claim is true.

## Set up a fresh checkout

Clone the public repository and run the remaining commands from its root.

```sh
git clone https://github.com/FRANCOIS128/atlas-ai.git
cd atlas-ai
```

The reader uses text by default. This checkout also includes the [optional OCR lab](#optional-ocr-lab).

The full stack was tested on Docker Desktop for Mac with Apple M3 Pro and 18 GiB RAM, Compose 2.32.4 and PostgreSQL 16.12 with pgvector 0.8.1. Allow 5 GiB free on the checkout filesystem after model preparation, plus space for Docker images, volumes and the model store. This is a local development setup. Keep it on a trusted machine.

If uv is absent, install the pinned tool in the checkout first.

```sh
python3.12 -m venv .cache/tools
.cache/tools/bin/python -m pip --isolated install --disable-pip-version-check uv==0.14.0
export PATH="$PWD/.cache/tools/bin:$PATH"
```

### Prepare the two local models

Install [Ollama](https://ollama.com/download). Reuse a loopback service or run `make models` in a separate terminal after `make setup`. If your service uses another port, export `ATLAS_OLLAMA_PORT` in each terminal first. Check the installed models and pull only missing weights.

```sh
export OLLAMA_HOST=127.0.0.1:${ATLAS_OLLAMA_PORT:-11434}
ollama list
ollama pull qwen3-embedding:0.6b
ollama pull qwen3:4b-instruct
```

The [frozen manifest](evaluation/freeze.json) records both SHA-256 digests and Ollama 0.40.25. Tags may drift. Docker Desktop routes container requests through `host.docker.internal`. Keep the host listener on loopback. If the bridge cannot reach it, use the [host development path](docs/LOCAL_GUIDE.md). No cloud model or paid API key is needed.

### Clean demo and regression path

Start in an idle checkout with unused Compose and demo names. See the [clean checkout checklist and measured run](docs/CLEAN_CHECKOUT.md). The following example reserves separate ports for the test database and the isolated demo. Change any busy ports before starting. The demo uses its own volumes and ignores general database settings. Use the same demo passwords on every invocation.

```sh
export COMPOSE_PROJECT_NAME=atlas_local7
export ATLAS_DB_PORT=55807 ATLAS_REDIS_PORT=16407 ATLAS_MINIO_PORT=19107
export ATLAS_PORT=38107 PORT=33107 ATLAS_DEMO_NAME=finch7
make setup
make doctor
make showcase-check
make db
make schema-check
make doctor-running
make lint
make test
make replay
```

Sign in at [the demo reader](http://127.0.0.1:33177) before stopping. The owner can also upload [Finch](examples/finch.md) into a new collection with **上传文档**, wait for **已就绪**, ask “Finch Recorder 按 Replay 时保存多少秒视频？” and open the citation. Sign in separately as `demo-reader` to check the read-only controls.

```sh
make showcase-stop
make stop
```

For a personal installation, use [the full stack instructions](docs/STARTUP.md#full-stack-on-docker-desktop). Never point demo provisioning at a personal library. Before upgrading an existing installation, back up its data, stop writers and follow the [explicit owner migration](docs/ACCESS.md#upgrade-from-a-personal-library). Migration 0009 requires an owner for existing content. The current schema ends at 0012.

## Commands

| Goal | Command |
| --- | --- |
| Check local dependencies and ports | `make doctor` before starting, `make doctor-running` after data services and migrations |
| Start, inspect or stop the ordinary stack | `make stack`, `make stack-status`, `make stack-stop` |
| Start or repeat the isolated demo | `make showcase` or `make showcase-check` including restart, then `make showcase-stop` |
| Diagnose database, object store and broker | `make service-report` |
| Python regression | `make test` for the default suite or `make test-real` with both live models |
| Reader with Node, npm and Chrome | `make web-setup`, `make web-types`, `make web-tests`, `make web-check` |
| Real upload, history and source navigation | `make reader-check` after web setup with the models ready |
| Historical experiments | `make replay` with locked dependencies and no inference |
| One new provisional run | `make reproduce-live` on the [frozen host and migrated test project](docs/REPRODUCE.md) |

[CI and local checks](docs/QUALITY.md) distinguish model doubles, browser fixtures and live runs. See the [workflow](.github/workflows/ci.yml), [test evidence](TASKS.md) and [roadmap](docs/ROADMAP.md).

## Optional OCR lab

**OCR stays off in the regular app.** The separate **Nacre** lab uses Apple Vision to transcribe eight image regions from four generated PDFs. It accepts only the fixed fixtures in a disposable workspace. Regular uploads still follow the original text path. No cloud vision service or new model download is involved.

![Nacre evidence and timing comparison](docs/images/nacre-comparison.svg)

Both completed pairs found six additional evidence pages at K=5. OCR added five supported answers and retained all four native successes. All nine supported answers in the OCR arm pointed to the correct regions. Both arms refused the two missing facts.

The first run shown above met the [on-demand rule](docs/VISUAL_PROTOCOL.md). Query p95 rose by 737 ms, indexing took 9.29 s and passage payload grew by 932 bytes. A repeat stopped at warm-up with HTTP 504. After local recovery, the [second complete pair](docs/VISUAL_COMPARISON.md#repeat-and-decision) reproduced the answers but missed the 3 s extra p95 limit by 4.12 s. Keep OCR confined to the disposable experiment. Neither pair met the default thresholds for supported answers, latency or independent review.

A3 failed citation validation even though the correct table value was transcribed. Neither direction was recoverable from the arrow labels. These 14 English development examples have no independent human judgments. VLM inference remains unmeasured. See the [per-category comparison](docs/VISUAL_COMPARISON.md), [source checks](docs/LOCAL_OCR.md) and [project status](docs/ROADMAP.md).

### Repeat the experiment

After `make setup`, use `make visual-replay` on any supported Python setup to regenerate both sets of counts and decisions. It requires no running services, Swift installation or model weights. Use a fresh Compose project and unused ports for live checks. Follow the [local prerequisites](docs/STARTUP.md), prepare both [pinned models](#prepare-the-two-local-models), and install Swift with macOS Vision. These commands assume the default Ollama port unless you export `ATLAS_OLLAMA_PORT` first.

```sh
export COMPOSE_PROJECT_NAME=atlas_nacre
export ATLAS_DB_PORT=55838 ATLAS_REDIS_PORT=16438 ATLAS_MINIO_PORT=19138
make db
make schema-check
make visual-live
make web-setup
make visual-browser
make visual-demo
```

The live command prints a new ignored results directory. Rerun its comparison with `uv run --locked python -m visual.delivery --from-run DIRECTORY`. Keep failures and never replace the archived pair with a better run. Browser checks require Chrome. The demo target sets `ATLAS_VISUAL_LAB=1` for its own process only. Enter a temporary password at the hidden terminal prompt, open the printed loopback URL and sign in as `demo-reader`.

Ask **How many seconds does the Nacre replay buffer store?** Click the citation and enlarge the highlighted scan. The answer should match the original sentence on physical page 1. Then ask **How long is the Nacre warranty?** The guide gives no warranty duration. Press Enter in the terminal to end this disposable demo. Run `make stop` with the same settings to stop the data services.

| Generated original page | Actual browser citation |
| --- | --- |
| ![Guide A PDF page one containing the replay specification](docs/images/nacre-page.png) | ![The reader cites and highlights 24 seconds on the scan](docs/images/nacre-reader.png) |

## Architecture

```mermaid
flowchart LR
    B[Browser] -->|Loopback| W[Next.js reader]
    W -->|Same-origin proxy| A[FastAPI]
    A --> P[(PostgreSQL + pgvector)]
    A --> M[(Private MinIO)]
    A --> Q[(Redis)]
    Q --> C[Celery worker]
    C --> M
    C --> P
    C -->|Embed| O[Host Ollama]
    A -->|Embed and generate| O
    D[Alembic] --> P
```

### Background imports

```mermaid
sequenceDiagram
    participant UI as Reader
    participant API as FastAPI
    participant Store as MinIO
    participant DB as PostgreSQL
    participant Worker as Celery
    UI->>API: Upload into a permitted collection
    API->>DB: Reserve document version
    API->>Store: Save original under an internal key
    API->>DB: Record queued job
    API->>Worker: Send job ID via Redis
    Worker->>Store: Fetch private original
    Worker->>Worker: Parse and embed with Ollama
    Worker->>DB: Recheck rights and publish eligible version
    UI->>API: Check persisted job status
```

A replacement targets an existing document. Its previous version stays active until the replacement succeeds. Historic citations keep their original version. An unavailable or revoked source never redirects to another edition.

### Search and answer

```mermaid
sequenceDiagram
    participant UI as Reader
    participant API as FastAPI
    participant DB as PostgreSQL
    participant LLM as Local Ollama
    UI->>API: Ask in the current collection
    API->>DB: Validate session and membership
    API->>LLM: Embed question
    API->>DB: Scope visible active versions before ranking
    DB-->>API: Top passages and locations
    API->>LLM: Request claims with exact quotes
    API->>API: Validate references and recheck access
    API-->>UI: Verified result, refusal or error
    UI->>API: Request the cited version and chunk
    API->>DB: Recheck current access
    API-->>UI: Original passage or unavailable status
```

## Data and permissions

- **Input** supports UTF-8 TXT and Markdown, text PDFs and DOCX up to 1 MiB. Sources use text lines, one-based physical PDF pages, or DOCX sections and blocks. The default import path skips scanned pages and does not interpret images or handwriting. The separate [OCR lab](#optional-ocr-lab) accepts only its generated PDFs.
- **Access** requires an active workspace membership. Owners manage roles and grants. Editors can modify permitted documents. Viewers can ask questions and read allowed sources. Document grants can narrow the workspace role. Collections filter content. Each conversation belongs to its author.
- **Revocation** applies to later requests, downloads and historical answers. Copies already delivered to a device cannot be withdrawn. Treat all document text as untrusted. Read the [access matrix](docs/ACCESS.md) and [regression limits](docs/PERMISSION_CHECKS.md).
- **Storage** uses private local volumes. Keep the generated local MinIO settings with the corresponding data. Routine stops preserve them. Never commit credentials, uploads, model weights or volumes.

## Run the API

The [host API walkthrough](docs/LOCAL_GUIDE.md#run-the-api) includes a signed-in shell helper, upload, search and question examples. See the [document routes](docs/DOCUMENT_API.md), [streaming and history protocol](docs/READING_API.md) and [strategy options](docs/RETRIEVAL.md).

## Troubleshooting

| Observation | First check |
| --- | --- |
| Browser cannot connect | Use the URL printed by the command. The demo defaults to 33177 and the ordinary reader to 3000. Check the selected project and terminal overrides. |
| Port already used | Change the ordinary ports or set `ATLAS_DEMO_OFFSET` for an isolated demo. Keep the new value in later commands. |
| Worker cannot index | Check Ollama digests, Redis and MinIO readiness. Inspect the migration service exit code and the worker health check. |
| Schema upgrade refused | Check the local owner and backup before applying the migration instructions. |
| HTTP 502 or missing support | Check the returned status. A rejected draft can have valid retrieval results. Read the [failure review](docs/EVALUATION_FAILURES.md). |

For more detail see [startup diagnostics](docs/STARTUP.md), [file recovery and limits](docs/LOCAL_GUIDE.md#original-files) and [contribution rules](AGENTS.md).
