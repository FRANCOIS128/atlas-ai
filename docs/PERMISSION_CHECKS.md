# Local permission regression report

The checks below exercise the [workspace policy](ACCESS.md) on loopback using temporary accounts, disposable databases and original manuals. They provide regression evidence for this implementation. They do not constitute independent security certification.

## Reproduce

Use the [local setup](../README.md#set-up-a-fresh-checkout), Docker Compose and the locked Python environment. Reserve distinct ports and a separate Compose project for tests. Install the reader dependencies with `make web-setup`. For live checks prepare the [two local models](../README.md#prepare-the-two-local-models) and keep Ollama on the configured loopback port. The browser checks use installed Chrome in headless mode.

```sh
make permission-check
make lint && make test
make test-real
make demo && make team-check
make web-check && make upload-check && make reader-check
```

The first command starts the local database, object store and broker. The default test suite includes the permission checks. Each test harness provisions its own accounts. No existing library or account is needed. Use `make stop` with the same project and port settings to stop those services. Never point a test at a personal or shared database.

The 44 targeted permission cases passed locally with model doubles. The default suite passed 206 tests and skipped the three optional live checks. With live services enabled, all 209 passed. The Node suites passed four authentication tests and 25 stream cases. Both Python runs emitted five deprecation warnings from the PDF binding. The live browser tests used Qwen3 Embedding 0.6B and Qwen3 4B Instruct. The four-strategy API check also used the local multilingual MiniLM cross-encoder.

The [push and pull request workflow](../.github/workflows/ci.yml) runs the complete default Python suite, checks migrations, and runs the Node authentication and stream tests. The live Ollama, ONNX and Chrome checks run locally. An individual CI run describes the exact commit it checked.

## Observed boundaries

| Scenario | Allowed path | Denied or interrupted path |
| --- | --- | --- |
| Upgrade | The named steward inherited collection 7, document 19, version 31, chunk 45, job 61, thread 72 and message 84 with original evidence intact. | An unnamed populated upgrade stayed at revision 0008. An empty upgrade created no account. Cross-workspace resource keys failed. |
| Account | A provisioned user signed in and restored a server-side session. | Expiry, replay after logout and a stale tab's account mismatch returned 401. Wrong-origin writes failed. Repeated failed logins hit the rate limit. |
| Membership | The writer edited the first workspace and read the second. The single-workspace reader could ask and read. | The reader's second-workspace request and attempted delete returned 403. Concurrent owner demotions preserved one owner. |
| Candidate scope | The permitted passage filled K = 1 across Dense, Keyword, RRF and reranked RRF. | Twelve strong hidden distractors and a second-workspace marker stayed out of captured SQL results, reranker inputs and generation prompts. |
| Source and thread | A live model answer linked to the allowed version. File, passage, context and history each returned 200. | The same routes returned 404 after document restriction. Losing even an uncited input hid the thread. A final SSE revocation event carried no answer. |
| Repeated access | A read grant restored the document and author history. Repeating the same paths under different accounts returned only their permitted markers. | Removing membership returned 403. Rejoining did not restore a revoked document grant. Responses carried `Cache-Control: no-store`. |
| Imports | An authorized retry reused existing chunks. A separate real worker interruption exercised recovery. | Injected role or grant changes stopped an unstarted read, a later embedding batch or publication. A simultaneous model failure did not trigger automatic redelivery. The old active version survived. |
| Reader | Two Chrome contexts and local models returned 47 and 20 seconds from different workspaces' `Finch.md`. | The editor lost write controls after demotion. A grant change produced 200, 404, 200. Removal cleared the open conversation and source, also after reload. A held upload did not submit the next file after switching. |

The [candidate tests](../tests/test_candidate_access.py) observe both database rankers before fusion, replace the score and generation functions with input recorders, and verify three reranker calls and eight generation calls across search, synchronous questions and SSE. The [marker test](../tests/test_permission_matrix.py) uses fresh random strings in documents and a private question. It checks repeated responses, original downloads, history, replays and Python log records at INFO and above. The [session tests](../tests/test_auth.py) also check for the synthetic password and session value. Test failures do not need the original text to identify the failing boundary.

There is no bulk export endpoint. The schema check and representative export paths verify its absence. Downloads use the authenticated version endpoint. The reader stores selection IDs, and the reranker caches its local model and tokenizer. There is no shared application answer cache. The worker receives an integer job ID and does not retain Celery task results. These checks do not audit service logs, browser profiles, model internals, backups or every unexpected exception.

## Retrieval and reader compatibility

The scope label changed to `workspace-grants-v1` in the experiment configuration. Both candidate queries apply the current session, workspace, membership, grant and active indexed version constraints before ranking and limiting results. Dense remains the default with K = 5, RRF uses c = 60 and depth 10 per route, and the reranker receives up to 10 candidates. The Phase 4 development data and rankings are unchanged.

After [preparing the optional reranker](RETRIEVAL.md#optional-local-reranking), run the following from the project root.

```sh
uv run --locked python -m experiments.baseline
uv run --locked python - <<'PY'
import json
from pathlib import Path

def rows(path):
    return json.loads(Path(path).read_bytes())["rows"]

assert rows(".cache/dense.json") == rows("experiments/results/dense.json")
PY
uv run --locked --extra rerank python -m experiments.verify_api
uv run --locked python -m experiments.report experiments/results
```

All 48 live Dense rankings matched the frozen development run for an authorized owner. The four-route smoke test checked both original manuals. Dense answers and reranked SSE cited line 5 of each file. Recomputing the committed development results selected Dense. This does not remeasure the latency of all four strategies after adding authorization.

In the browser, the PDF citation opened physical page 2 of Finch and the DOCX citation opened block 3 under Heron Recorder / Replay buffer. The desktop and mobile checks restored history, switched collections and recovered from a deliberate stream disconnect. The reader tests check for console errors and unfinished API requests. The role changes use real API requests. Faults such as the interrupted stream, unavailable logout and held upload are deliberately injected.

## Operational limits

- Stop all old API, reader and worker processes before migration. Back up the database and private objects together. Use the named owner procedure. Older files inherit access in Personal, so apply restrictions before adding members or start a separate workspace.
- Do not grant untrusted people local machine, database, object store or broker access. The development services and plain HTTP cookies assume one trusted host. Before any hosted use, isolate origins and services, require HTTPS and Secure cookies, replace development credentials, review identity recovery, retention, auditing, abuse controls and backup access, and obtain a separate security assessment.
- Server checks cannot recall a downloaded file, a screen already rendered, or input already sent to a local model. A change after the last check can race with transmission. Active readers poll about every three seconds and refresh on focus. Background throttling and network delays can lengthen the display window.
- Removing a member clears grants but preserves attributed threads. Rejoining can restore personal history when every source is accessible. Demotion caps grants without erasing them. Check existing grants before promoting someone again. Owners replace an entire grant list, so coordinate simultaneous changes.
- Import retry records the authorized retrier. This is not an immutable audit log. Historical source dependencies are application-managed. Use supported writers and consistent restores. An editor submitting an identical filename and exact bytes may infer an existing restricted upload from duplicate handling. The tests do not measure timing or other side channels.
