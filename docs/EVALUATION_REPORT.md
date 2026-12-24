# Independent evaluation · provisional

**Holdout acceptance is pending.** The [proposed bank](../evaluation/materials.json) has 96 questions from 12 original manual families, split evenly between English and Chinese. No human has confirmed a label (0/96). No holdout request has been run. The development overlap screen reported no lexical flags. Semantic independence and evidence quality still require review.

This report covers only the eight questions in [the smoke corpus](../evaluation/smoke/). The example highlights a gap between retrieval and delivery. All six answerable questions had their required evidence within the first three ranks. Only four produced a validated answer. Two drafts failed product validation despite relevant first hits. These examples cannot estimate general performance.

## Scope and provenance

| Field | Frozen value |
| --- | --- |
| Product | `be70b83b435d5f25ebb14c71a4f254ddfd814f9b`, migration 0012, TXT processor txt-v1 |
| Run | `smoke-v1`, eight committed queries in one process with no retries |
| Configuration ID | `e6756d8e6b0e884613f8e7827a62c761d9a73c2729aabf426bf299ab31529b77` |
| Protocol | [atlas-independent-v1](EVALUATION_PROTOCOL.md), [system and model fingerprints](../evaluation/freeze.json) |
| Models | Ollama 0.40.25, `qwen3-embedding:0.6b`, `qwen3:4b-instruct` |
| Retrieval | Exact pgvector cosine Dense, five candidates, K = 5, no fusion or reranking |
| Delivery | Authenticated serial FastAPI TestClient calls to `/ask`, one unscored warm-up, 120 s per Ollama request |
| Machine | Apple M3 Pro, 18 GiB, macOS 26.7.3, PostgreSQL 16.12 with pgvector 0.8.1 |

The default retriever is unchanged from Phase 4. Phase 5 added workspace and grant filtering before ranking. The experiment uses an isolated owner with access to all three smoke manuals. The product receives a collection and question. Evaluation labels never enter the request. The [runner](EVALUATION_RUNNER.md) binds the exact prompt, decoding settings, driver and dataset to the recorded configuration. Comparing these observations with development-set results would mix protocols and samples.

## Outcomes and rule checks

[The summary](../evaluation/summary.json) separates model output, rule results and human review. Under each question, follow the event filename into [the journal](../evaluation/results/smoke-v1/) for document, version, chunk, rank, locator, score and quote evidence. The session field is an independent process nonce. The journal contains only original sample material. [The failure analysis](EVALUATION_FAILURES.md) gives the hand calculation and limits on interpreting validation failures.

| ID | Product status | Required evidence ranks | Accepted citations by file and line |
| --- | --- | --- | --- |
| S01 | invalid_citation | 1 | None |
| S02 | answered | 1 | orbit-r2.txt:5 |
| S03 | answered | 1, 2 | orbit-r1.txt:1 and orbit-r2.txt:1 |
| S04 | answered | 1 | orbit-r1.txt:3 |
| S05 | insufficient_evidence | No requirement | None |
| S06 | invalid_citation | 1 or 2, same evidence group | None |
| S07 | answered | 2, 1 | orbit-r1.txt:5 and orbit-r2.txt:5 |
| S08 | insufficient_evidence | No requirement | None |

| Measure | Numerator / denominator | Value |
| --- | ---: | ---: |
| Macro Recall@1 | 5 / 6 answerable questions | 83.3% |
| Macro Recall@3 | 6 / 6 answerable questions | 100% |
| Macro Recall@5 | 6 / 6 answerable questions | 100% |
| MRR@5 | 6 / 6 answerable questions | 1.000 |
| All required multi-document evidence at five | 2 / 2 multi-document questions | 100% |
| Answer coverage | 4 / 8 questions | 50% |
| Answerable coverage | 4 / 6 answerable questions | 66.7% |
| Explicit correct refusal | 2 / 2 unanswerable questions | 100% |
| Explicit false refusal | 0 / 6 answerable questions | 0% |
| Literal aliases present | 6 / 8 required facts | 75% |
| Citation identity, location, excerpt and quote checks | 6 / 6 returned citations | 100% |
| Missing or unresolved claim citations | 0 / 6 delivered claims | 0% |
| Rejected draft | 2 / 8 questions | 25% |

The recall numerators sum per-question fractions. Empty retrieval, unobserved rankings, permission denials and timeouts each occurred on 0/8 requests. The rejected drafts remain in coverage and required-fact denominators. The six returned citations exclude rejected drafts. Valid source links and matching numbers alone cannot establish semantic support.

| Human axis | Reviewed / eligible claims | Positive / reviewed | Reviewer disagreements / paired |
| --- | ---: | ---: | ---: |
| Factual correctness | 0 / 6 | 0 / 0, pending | 0 / 0, pending |
| Support from cited evidence | 0 / 6 | 0 / 0, pending | 0 / 0, pending |

## Latency and compute

All samples fall below 20 observations. Nearest-rank p95 is the maximum for these groups. Times reflect local calls including failed requests where observed. They exclude ingestion, offline evaluation and browser overhead.

| Measurement | n | Failed requests in group | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Retrieval | 8 | 2 | 95.70 | 142.84 |
| Reranking inactive | 0 | 0 | — | — |
| Generation | 8 | 2 | 2446.98 | 4753.70 |
| First usable validated answer | 4 | 0 | 2657.95 | 5051.75 |
| End to end | 8 | 2 | 2595.13 | 5051.75 |
| First measured request after warm-up | 1 | 1 | 2167.61 | 2167.61 |
| Subsequent measured requests | 7 | 1 | 2657.95 | 5051.75 |
| Separate warm-up | 1 | 0 | 1021.17 | 1021.17 |

Ollama reported 247 embedding input tokens, 3,382 chat prompt tokens and 524 generated tokens across all eight requests, with 8/8 counters available for each. These totals include failed drafts and exclude the separate warm-up. Load durations are recorded per query. Initial model residency, controlled cold starts, peak memory, energy and monetary cost were unmeasured. Local inference consumes compute even without an API invoice.

## Replay from the recorded evidence

From the repository root with the locked dependencies installed, run the following commands. No database, browser or model is needed for replay.

```sh
make evaluation-report
mkdir -p .cache
uv run --locked python -m evaluation.report > .cache/recomputed.json
cmp evaluation/summary.json .cache/recomputed.json
```

The Make target validates the independent inventory, journal chain, product source, protocol, data, run identity and exact regenerated JSON. Use the Phase 6 revision containing this report and matching journal. The product commit alone predates the evaluation tools. Never edit evidence to fit a newer evaluator.

## New inference run

Use the pinned local models on loopback and the frozen hardware and software. Set unused ports and a dedicated Compose project. The sample below uses the model port used during collection. Change that port if the same local service is listening elsewhere. Do not migrate an existing personal library.

```sh
export COMPOSE_PROJECT_NAME=atlas_phase6_replay
export ATLAS_DB_PORT=55776 ATLAS_MINIO_PORT=19076 ATLAS_REDIS_PORT=16376
export ATLAS_OLLAMA_PORT=11573
make db && make migrate
make evaluation-smoke
make stop
```

The target prints a new run directory under `.cache/atlas-eval/`, seals the evidence and prints its own summary. Recompute it with `uv run --locked python -m evaluation.report <directory>`. An interrupted run can [resume using the original run ID](EVALUATION_RUNNER.md). Seal it after completion. A separate invocation of the new-run command reproduced all eight statuses, returned answers and rule outcomes locally. Timing varied. The table uses the original run only.

## Outstanding work before acceptance

1. Review every proposed holdout question and source, check family independence, resolve disputes in a new revision if needed and [lock genuine confirmations](LABEL_REVIEW.md).
2. Recheck the frozen environment. Run the locked set once with `uv run --locked python -m evaluation.run --run-id independent-v1 --split holdout --labels .cache/labels.lock`. Preserve errors and seal the complete run using `uv run --locked python -m evaluation.evidence seal .cache/atlas-eval/independent-v1`.
3. Collect separate [blind claim reviews](EVALUATION_FAILURES.md#independent-human-review). For a sealed holdout, supply the matching lock and one or two local sheets to `uv run --locked python -m evaluation.report .cache/atlas-eval/independent-v1 --labels .cache/labels.lock --review .cache/reviewer-a.csv --review .cache/reviewer-b.csv`. Without sheets the human fields remain pending.
4. Review missing decisions, disagreements and failures before sign-off. The tool always emits a provisional status and leaves acceptance to human reviewers. Do not tune on this holdout or choose the most favorable repetition.
