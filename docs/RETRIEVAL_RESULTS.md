# Retrieval on Atlas development set v1

## Decision

Keep **Dense** as the default. The [frozen rule](../experiments/dev/protocol.md#default-decision) requires at least 2 percentage points of extra macro Recall@5. With Dense already at 98.86%, even perfect recall could add only 1.14 points. The [selector](../experiments/decision.py) applies the original cutoffs to unrounded scores and excludes the depth diagnostics. No threshold changed after seeing these results.

- Use Keyword explicitly for exact codes when the query and text share a spelling. It saved 88.06 ms at p95 against Dense but lost 30.68 percentage points of Recall@5 across the full set.
- RRF lost 10.23 points of Recall@5 and added 8.10 ms at p95. Its extra exact matches sometimes displaced the correct English text for a Chinese question.
- Reranking found all passages for 14 of 14 multi-evidence questions, up from 13 of 14. Relative to Dense it added 1.14 points of Recall@5 and lost 0.01894 MRR@5. The added latency was 52.95 ms at p50 and 68.23 ms at p95. The route passed the MRR, All@5, error and latency gates. Its sole extra passage came from D16.

All four strategies ran with their actual dependencies. The small sample and the ceiling on this metric limit the conclusion. The run cannot estimate quality on unseen documents, measure human agreement or select a production latency budget.

## Reproduce

Use the [local prerequisites](../README.md#prepare-the-two-local-models) and the [optional reranker setup](RETRIEVAL.md#optional-local-reranking) once. The following command rebuilds the index and runs all routes, including two depth diagnostics.

```sh
make benchmark
```

Results appear in `.cache/atlas-dev/`. Without local weights, rerank calls retain RRF hits, log a reason and receive no credit. A wholly unavailable route has null quality metrics. To reproduce the published summary and ranking table from saved evidence without models, Docker or network access, run the following in the installed Python environment.

```sh
uv run --locked python -m experiments.report experiments/results
```

Compare [raw requests](../experiments/results/requests.jsonl), [rankings](../experiments/results/rankings.md), [summary](../experiments/results/summary.json) and [machine and configuration](../experiments/results/run.json). The offline report verifies the run digest, configuration fingerprint, matching [manifest](../experiments/dev/manifest.json) and complete set of query, route and pass keys. Latencies vary across live runs.

### Configuration for an independent evaluation

Use the [run configuration](../experiments/results/run.json) as a development reference. Its SHA-256 fingerprint is `00a7e58ed994ea0946e590f49c497f715cb6d1912be5a8589b0c0b476a304777`. The [development manifest](../experiments/dev/manifest.json) SHA-256 is `25f1de0e5455d270a72e4e049f020bebe98a2fb66aa057fdd7d808269abd9cba`. Keep the default at Dense, K at 5, the query instruction unchanged and exact cosine ranking enabled. The runtime [override and rollback switches](RETRIEVAL.md#runtime-selection) leave the saved experiment unchanged. Future independent evaluation must keep its questions and labels separate from this development run.

## Measurement

The [protocol](../experiments/dev/protocol.md) and [queries](../experiments/dev/queries.jsonl) were committed before the first ranking. The six original manuals supplied 57 passages. Published editions coexist as separate manuals. Twelve requests restrict candidates to three manuals. The rest allow all six. Labels were AI-authored with mechanical checks. These are development results. No Phase 6 holdout data was used.

One Apple M3 Pro with 18 GiB RAM ran PostgreSQL 16.12, pgvector 0.8.1, Ollama 0.40.25 with Qwen3 Embedding 0.6B and a CPU int8 mMARCO MiniLM cross-encoder. The harness calls the same retrieval function as the API on one freshly imported index. It times a new database session through result materialization and session close. It excludes import, HTTP transport to FastAPI, scoring and answer generation. Calls to local Ollama are included. No answer generation ran in these trials.

Each route has one first-use request (pass -1), one warmup (0), then 48 questions × 3 passes with rotating order. The 876 records include 864 timed requests. Quality uses 132 observations per route, including 42 with multiple evidence passages. All 144 requests count for steady-state latency, including 12 negatives. Repeats measure execution variability and do not add independent questions. There were zero errors and zero degradations. All Dense rankings matched the earlier [snapshot](../experiments/results/dense.json).

## Primary comparison

Quality is on a 0–1 scale. All@5 requires every relevant passage on the multi-evidence subset. Times are milliseconds.

| Strategy | Recall@1 | Recall@3 | Recall@5 | Hit@5 | MRR@5 | All@5 | p50 | p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense | .7614 | .9659 | .9886 | 1 | .9508 | .9286 | 74.51 | 101.26 |
| Keyword | .5227 | .6023 | .6818 | .7500 | .6591 | .4286 | 8.16 | 13.20 |
| RRF | .6364 | .7500 | .8864 | .9091 | .8121 | .8571 | 83.24 | 109.36 |
| RRF + reranker | .7386 | .9886 | 1 | 1 | .9318 | 1 | 127.46 | 169.49 |

Each route returned five candidates on every unsupported request, 60 candidates per route across all passes. A list of matches cannot establish answerability. These retrieval observations measure neither abstention nor answer correctness.

### Where the ordering changed

Each cell shows Recall@5 / MRR@5. The groups use the single primary label assigned to each question.

| Type | Questions | Dense | Keyword | RRF | RRF + reranker |
| --- | ---: | ---: | ---: | ---: | ---: |
| Codes | 9 | 1 / .815 | 1 / 1 | 1 / 1 | 1 / 1 |
| Abbreviations | 7 | 1 / 1 | 1 / .929 | 1 / 1 | 1 / 1 |
| Cross-language | 7 | 1 / 1 | .143 / .143 | .714 / .390 | 1 / .833 |
| Paraphrases | 7 | 1 / 1 | .571 / .464 | .714 / .607 | 1 / .833 |
| Comparisons | 7 | .929 / .929 | .571 / .571 | .929 / .893 | 1 / 1 |
| Edition conflicts | 7 | 1 / 1 | .714 / .750 | .929 / .929 | 1 / .905 |

- **D25–D27.** Keyword placed E-417, E-417B and TS-410S at rank 1. Dense placed the same passages at 2, 3 and 2. On D27 the first Dense hit described the similar TS-410. The exact identifier distinguished the models.
- **D08.** The Chinese backup-channel question shares the name Reed with many English passages. Dense put `reed2:17` first. Keyword and fusion both pushed it outside five. Reranking recovered it at 3. A shared product name carries little information about the feature.
- **D16.** Dense found the first Reed cue instruction at 1 and missed the Ridge instruction in five. RRF missed Reed but recovered Ridge at 4. Reranking found both at 1 and 2. This one question accounts for the full Recall@5 gain over Dense.
- **D46.** Dense placed both contour instructions in the first two. Reranking promoted two profile sampling intervals ahead of them, leaving the actual contour settings at 3 and 4. All@5 masks this loss in first-hit quality.

## Latency and workload

First-use and warmup are individual totals. Other columns are per-stage medians, which do not sum to the median total. Embedding includes model identity checks. SQL includes result decoding. Verification rechecks publication after both paths.

| Route | First | Warmup | Embed | Dense SQL | Keyword SQL | Fusion | Rerank | Verify |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense | 45.06 | 46.09 | 65.56 | 4.25 | — | — | — | — |
| Keyword | 7.78 | 10.71 | — | — | 4.55 | — | — | — |
| RRF | 44.05 | 50.59 | 65.92 | 4.74 | 5.41 | .04 | — | 1.54 |
| RRF + reranker | 1007.48 | 86.97 | 66.61 | 4.98 | 5.66 | .08 | 43.42 | 1.99 |

The first reranking stage took 951.80 ms including file verification, tokenizer and ONNX initialization. Subsequent requests reused the loaded model. Indexing had already exercised the embedding server. Database, OS and model caches were left intact. No application query embeddings or results were cached. Fully cold machine startup and concurrent throughput remain unmeasured.

### Depth diagnostic

Raising each list limit from 10 to 20 increased average returned entries from 19.77 to 36.90 and distinct union size from 13.81 to 21.98. Exact scans still consider all eligible passages. Both rerankers scored 10 pairs per request. Deeper fusion changes which pairs survive. The depth-20 RRF route reached .9318 Recall@5, .8254 MRR@5 and 111.90 ms p95. Adding reranking at that depth reached .9886, .9356 and 162.35 ms. This single run does not establish a latency improvement. Neither diagnostic enters default selection.

## Runtime verification

With the optional model installed, Compose running (`make db`) and the default settings, run the following check on a fresh temporary library.

```sh
uv run --locked --extra rerank python -m experiments.verify_api
```

This separate smoke test sent the same Chinese comparison through the four live search paths, the default synchronous answer and a reranked SSE answer. It used the original Finch and Heron examples outside the development benchmark. Both answers cited the correct replay limits, Finch at 20 seconds and Heron at 90 seconds, each from line 5 of its own Markdown version. The streamed result matched saved history. The reader check (`make reader-check`) resolved the same facts to PDF page 2 and DOCX block 3 on desktop and mobile Chrome viewports. Both recovered from an intentionally interrupted stream.

The API tests also exercised a real loopback timeout, an empty model directory, a forced Dense override, an invalid quote from a model double, empty document scopes, other collections and pre-migration messages. Playwright used synthetic history to check fallback notices, unavailable versions and scoped retries. Retrievers and the cross-encoder received no generated answers or relevance labels. The evaluator used the labels to score the rankings.
