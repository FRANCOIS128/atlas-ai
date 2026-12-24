# Paired evidence on Nacre

The [frozen design](VISUAL_PROTOCOL.md) contains 12 answerable questions and two absent facts. Each arm processed the same four PDF digests and 14 requests once, after one unrelated warm-up. The [text run](../visual/text.json), [OCR run](../visual/ocr.json) and [per-request comparison](../visual/comparison.json) contain all outcomes. Run `uv run --locked python -m visual.score` offline to recompute the comparison. The [visual model probe](LOCAL_OCR.md#vision-language-model-boundary) found no local vision generator.

## Original pair

Each pair reads **text → text with OCR**. Page hit means any of five ranked chunks came from the right physical page in the scoped version. Support requires the allowed fact, a verified quote and a consistent source. Location additionally requires region IoU of at least 0.5. These three counts and wrong refusals use answerable questions as the denominator. Both arms correctly refused 2/2 absences. Neither delivered an unsupported claim under the automatic rules. A3 failed citation validation with OCR and stays in all applicable denominators.

| Type | n | Page hits | Supported | Located | Wrong refusals | Query p50 ms | Query p95 ms |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| Selectable | 2 | 2 → 2 | 2 → 2 | 2 → 2 | 0 → 0 | 2385 → 1746 | 2454 → 2041 |
| Scanned | 2 | 0 → 2 | 0 → 2 | 0 → 2 | 2 → 0 | 519 → 1920 | 585 → 1946 |
| Table | 2 | 0 → 2 | 0 → 1 | 0 → 1 | 2 → 0 | 580 → 2347 | 599 → 3192 |
| Arrow | 2 | 0 → 2 | 0 → 0 | 0 → 0 | 2 → 2 | 534 → 825 | 558 → 923 |
| Mixed, left | 2 | 2 → 2 | 2 → 2 | 2 → 2 | 0 → 0 | 2097 → 1891 | 2439 → 1920 |
| Mixed, right | 2 | 2 → 2 | 0 → 2 | 0 → 2 | 2 → 0 | 577 → 2085 | 628 → 2219 |
| Absent | 2 | — | — | — | — | 504 → 798 | 656 → 843 |
| Overall | 14 | 6/12 → 12/12 | 4/12 → 9/12 | 4/12 → 9/12 | 8/12 → 2/12 | 585 → 1920 | 2454 → 3192 |

The first four native successes all survived. A6 and B6 show why page hits can mislead. The native left column identifies the right page but cannot answer the purge question in the raster column. OCR adds 12 and 35 minutes. Both arrows remain unreadable. On A3 a prior refusal became an invalid citation. B3 returned 82 milliseconds with the Blue row quote and Boost heading in the passage. A correct OCR cell does not guarantee a valid generated quote.

## Costs and limits

| File group | One-time import ms | UTF-8 text and section bytes |
| --- | --- | --- |
| Two selectable controls | 4207 → 2932 | 84 → 84 |
| Two shared five-page guides | 1015 → 6357 | 132 → 1064 |
| Total | 5222 → 9289 | 216 → 1148 |

Indexing includes synchronous imports and embeddings. The six non-control categories share the same guides. Their costs cannot be added across categories. The byte proxy excludes vector, database and image overhead, model memory and energy. Those costs are unmeasured. End-to-end query timings cover authenticated in-process FastAPI calls with live local models. They exclude the separate ranking probe, image opening and browser rendering. Nearest-rank p95 is the slowest sample at n=14. Generating five more answers changes the latency mix. Host load, model residency and fixed run order can also affect timing. These results cannot isolate the causal latency of OCR per answer.

Both runs used Apple M3 Pro with 18 GiB, macOS 26.7.3, Ollama 0.40.25, Qwen3 embedding 0.6b and Qwen3 4b instruct with the frozen digests. Docker Desktop returned HTTP 500. Both arms used private local MinIO 2025-10-15, PostgreSQL 16.2 with pgvector 0.6.2 and schema 0012 in fresh databases. The usual Compose versions differ. No visual tasks used Redis or Celery. These fixtures and rule checks are machine-authored. There are zero independent human reviews and no human agreement estimate. The Phase 6 holdout remains separate.

## Repeat and decision

Under the frozen rule, the original comparison qualified for on-demand use. The first attempt to reproduce it stopped during the unrelated warm-up. The text upload returned HTTP 504 before any measured questions. A separate embedding probe timed out on the same listener. This failed attempt has no scores. Keep such failures separate from refusals. New runs save a minimal failure record under their own ignored directory.

For the recovery check, a fresh loopback Ollama process used the same binaries, weights, model hashes and settings. The [text record](../visual/recheck/text.json), [OCR record](../visual/recheck/ocr.json) and [per-category totals](../visual/recheck/comparison.json) reproduce the same rankings, answers, abstentions, A3 failure and locations. Only the timings differ. Run `make visual-replay` for both complete pairs or `uv run --locked python -m visual.delivery --from-run visual/recheck` for the second alone. Run `uv run --locked python -m visual.chart` to regenerate the first pair's figure.

| Complete pair | Query p50 ms | Query p95 ms | Extra p95 ms | Total indexing ms | Rule outcome |
| --- | --- | --- | ---: | --- | --- |
| Original | 585 → 1920 | 2454 → 3192 | 737 | 5222 → 9289 | On demand |
| After recovery | 4128 → 13012 | 15026 → 22150 | 7124 | 10992 → 37584 | Off |

The extra p95 uses the unrounded measurements. The second pair exceeded the 3000 ms budget. Neither pair reached six additional supported answers, a 500 ms or smaller p95 increase or complete human review. **Keep the product on text only.** Preserve an opt-in, fixture-only lab for reproducing the evidence. Do not pool runs or select a faster result. These measurements cannot determine the cause of the slowdown.

If a local model process stops responding, preserve the run directory. Check the model tags and available memory. With the pinned weights already installed, choose an unused loopback port, export the same `ATLAS_OLLAMA_PORT` in both terminals, run `make models` in one and `make visual-live` in the other. Stop only the model process you launched.

## Reader check

With Chrome, Swift and local services ready, run `make web-setup` then `make visual-browser`. Playwright signs in to the production Next.js build against two different isolated APIs. Native mode has no visual endpoint. In the visual lab, a viewer clicks a verified citation and the test compares the highlighted PNG pixels and version metadata with the original. The owner replaces the guide and restricts access. Previously delivered copies cannot be withdrawn. New requests must fail after revocation. The first pre-build check timed out at login. The rebuilt reader passed the flow.
