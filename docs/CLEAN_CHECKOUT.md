# Clean checkout acceptance

## Repeat the check

1. Clone the private repository into an empty directory. Check out the intended commit and record `git rev-parse HEAD`. Confirm `git status --porcelain` is empty. Start without a virtual environment, a project cache, an environment file or installed JavaScript packages in that checkout.
2. Follow the [bootstrap and model instructions](../README.md#set-up-a-fresh-checkout). Use an available loopback port for the model service. Confirm the model tags and digests before testing.
3. Follow the [demo and regression commands](../README.md#clean-demo-and-regression-path). Choose unused names for both projects and unused ports. Keep all overrides in the same shell through shutdown. Never copy an earlier checkout's demo marker or storage configuration.
4. Wait for the restart check and sign in through the printed URL. Follow the [walkthrough](LIVE_DEMO.md). Check the two source sentences and the unsupported refund question. Use a separate viewer context and wait for both document cards before checking access.
5. As the owner, create a different collection and upload [Finch](../examples/finch.md). Wait for **已就绪**, ask “Finch Recorder 按 Replay 时保存多少秒视频？”, open the first citation and reload. Reopen the citation and compare it with [line 5](../examples/finch.md#L5).
6. Record test counts, skips and the [offline replay](REPRODUCE.md) output. For live coverage, run `make test-real` or the individual tests below. For browser coverage, run `make web-setup`, `make web-types`, `make web-tests`, `make web-check` and `make reader-check` with a local Chrome installation.
7. Run `make showcase-stop` with the matching demo name and offset, then `make stop` with the matching regression project. Verify no containers in either project are running. Leave the volumes and local configuration together. Confirm the tracked files are unchanged.
8. For any subsequent commit, compare changed paths with the acceptance revision. Repeat affected checks and look up the push workflow for the exact final SHA. Keep remote results separate from the model runs.

## Observed run on 2026-12-24 UTC

The clean local clone started at `8633783d7fd8f534262b4a651a2d5833e0eac423`, verified against the private remote. It used a separate Git object store, fresh project names and new data volumes. The host retained package caches, Docker image layers and the running Ollama service. Timings include concurrent work and exclude downloading model weights.

- Apple M3 Pro, 18 GiB, macOS 26.7.3, Docker 27.5.1 and Compose 2.32.4.
- Python 3.12.0, uv 0.14.0, Node 20.16.0 and npm 10.8.1. See the [verified runtime versions](STARTUP.md).
- Ollama 0.40.25 on `127.0.0.1:11573` with the [frozen digests](../evaluation/freeze.json) for `qwen3-embedding:0.6b` and `qwen3:4b-instruct`.
- The regression project used `atlas_checks`, PostgreSQL 55807, Redis 16407 and MinIO 19107. The two [isolated demos](SHOWCASE.md#isolation-and-cleanup) used separate accounts and volumes.

| Operation | Elapsed | Evidence |
| --- | ---: | --- |
| Local tool environment, pinned uv, setup and doctor | 14 s | Locked installation and prerequisite checks passed. |
| Demo `reader` including restart | 117.3 s | Web 33177 and API 38177 on loopback. Both originals, history, viewer reads and an HTTP 403 for viewer creation of a collection survived restart. |
| Separate demo `second` with offset 30 | 243.5 s | Web 33207 and API 38207. The worker exceeded the 10 s health probe timeout several times before becoming healthy within the existing retry window. Restart passed. |
| Second demo including browser steps | 278.4 s | Owner and viewer used isolated browser contexts. New upload, live answer, source and reload passed without page errors. |
| Data services, migrations, doctor, lint, default tests and replay | 364 s | Alembic 0012 with no drift. 322 passed, 3 live tests skipped by default, 5 SWIG deprecation warnings. |
| Three live cases below | 71.03 s in pytest | All three passed with five SWIG warnings. |
| TypeScript and Node tests | 9 s | 5 proxy and 25 stream checks passed. |
| Production build and browser smoke | 50 s | Workspace, chat and reader scripts passed with fixtures for network and citation behavior. |
| Live reader including build | 60 s | Desktop and mobile Playwright runs located 20 seconds on Finch PDF page 2 and 90 seconds in Heron DOCX block 3. Both recovered from a deliberate stream interruption and verified reload and collection isolation with no pending requests or console errors. |

The first browser check opened the owner citations but counted viewer cards as soon as the role label appeared. It observed zero and failed. In the second project the check waited for the second card, then verified exactly two files, no upload or update controls and an empty viewer history. Both [R1](../examples/finch-r1.md#L5) and [R2](../examples/finch-r2.md#L5) highlighted the correct English sentence on line 5, with 20 and 47 seconds respectively. The refund question returned insufficient evidence. The fresh upload in a new collection returned 20 seconds and reopened at line 5 after reload.

```sh
ATLAS_REAL=1 uv run --locked pytest -q \
  tests/test_answers.py::test_live_cited_answer_and_refusal \
  tests/test_search.py::test_real_cross_language_ranking \
  tests/test_lifecycle.py::test_real_document_lifecycle
```

The historical replay selected Dense again. Both provisional smoke journals matched across all eight statuses, ordered results, source lists and answers. The two citation validation failures remain in the records. No independent labels were reviewed. See the [experiment comparison](REPRODUCE.md#single-observed-repeat) for denominators and the limits of the live repeat.

Both demos and the regression project stopped with zero running containers and three retained volumes each. The clean checkout had no tracked changes or untracked files in `git status`. On this Docker host choose new names for another checkout, even after stopping the first one. The retained volumes still belong to their original project.
