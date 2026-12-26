# Reproduce the local experiments

## Historical replay

Run `make setup` and `make replay` in the project root. After dependency installation the replay needs neither Docker nor models. It writes a fresh directory under `.cache/atlas-reproduction/` and prints its location.

- **Development set.** [Six manuals and 48 questions](../experiments/dev/) produced [876 requests](../experiments/results/requests.jsonl), including initial, warm-up and depth checks. The replay verifies the source manifest, configuration and request keys, then checks `development/rankings.md` and `development/summary.json` byte for byte. The frozen decision still selects Dense. See [Phase 4 results](RETRIEVAL_RESULTS.md).
- **Provisional smoke set.** The [Phase 6 journal](../evaluation/results/smoke-v1/) is bound to the product source, labels, prompt, configuration and driver. The replay verifies checksums and reproduces `smoke.json` byte for byte. The [96 proposed independent questions](LABEL_REVIEW.md) remain unreviewed. The replay reads the separate smoke material only.
- **Repeatability.** The [single new journal](../reproduction/reproduction-8c99c0adfe364d279a76d95549ac86e8/) is also sealed. The replay regenerates `comparison.json` against the first full smoke run. This step compares two saved records and performs no inference.

## One new live run

The optional UI language hint changed the API source fingerprint. The bilingual checkout accepts the two pinned source fingerprints for offline replay. It cannot certify new inference against the previous product freeze. For either `make reproduce-live` or `make visual-live`, use a separate checkout of the last pre-localisation revision. Keep its test project and ports separate from any running stack.

```sh
git worktree add --detach ../atlas-frozen 2ef275866f670000366bd18b9ee5ebb034bf2471
cd ../atlas-frozen
make setup
uv run --locked python -c 'from evaluation.protocol import frozen, product; assert product() == frozen()["product_hash"]'
```

To exercise the current bilingual reader with real models, use [the language check](LOCAL_GUIDE.md#language-and-answer-preferences) in the current checkout instead.

Use the [frozen Phase 6 environment](EVALUATION_REPORT.md#new-inference-run), with a separate migrated test project and both Ollama models on loopback. Run `make reproduce-live` once. It prints a new journal path and a comparison directory. To check that run again without inference, use `uv run --locked python -m scripts.reproduce --compare <journal-directory>`. Preserve any interrupted attempts and follow [the runner instructions](EVALUATION_RUNNER.md) to resume them with the same ID. Seal the completed journal before comparison.

The live command reruns the eight smoke queries in their original order. It uses the authenticated product path and Dense at K = 5. The two runs must have the same configuration ID, split and complete ordered query IDs. Source comparison includes the rank reference, filename, version, location, excerpt and quotes. Ranking comparison uses ordered source locations and text hashes. Database sequences and timing are outside these identity checks. A mismatch is recorded for inspection. It never triggers an automatic repetition or changes a score.

## Single observed repeat

Both runs used configuration `e6756d8e6b0e884613f8e7827a62c761d9a73c2729aabf426bf299ab31529b77`. No strategy, decoding or scoring parameter changed.

| Observation | Phase 6 recorded | Phase 7 live repeat |
| --- | ---: | ---: |
| Answered | 4/8 | 4/8 |
| Explicit insufficient evidence | 2/8 | 2/8 |
| Invalid citation, S01 and S06 | 2/8 | 2/8 |
| Returned citations | 6 | 6 |
| End to end p50 | 2595.13 ms | 2639.31 ms |
| End to end p95 | 5051.75 ms | 5178.79 ms |

All eight statuses, answer strings and ranked source lists matched. Six of six returned citation records matched. Four requests had no returned citations, so matching empty lists contribute to the eight per-question source comparisons. The [validation failures](EVALUATION_FAILURES.md) remain visible. No human judgments were added. With only eight requests the nearest-rank p95 is the slowest request. Model residency, caching, scheduling and hardware can change timings. A fixed seed cannot guarantee identical output across runtimes. This exercise supplies no independent quality estimate.
