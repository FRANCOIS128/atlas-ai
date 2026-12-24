# Local evaluation runner

Follow [the freeze](EVALUATION_PROTOCOL.md). Set a dedicated Compose project and unused loopback service ports as in the README. Start the test services, migrate that empty library, and supply the pinned Ollama service on loopback. The live guard checks the product source, machine, schema, model digests and settings. Only the measurements use this machine check. Offline review and replay work without inference.

```sh
make db && make migrate
uv run --locked python -m evaluation.protocol
uv run --locked python -m evaluation.run --run-id practice --limit 1
uv run --locked python -m evaluation.run --run-id practice
```

The second invocation resumes the same smoke run. Omit the limit to process all remaining queries. Use a fresh ID for a new experiment. The holdout command additionally needs `--split holdout --labels .cache/labels.lock` after [human review](LABEL_REVIEW.md). Never substitute a smoke lock or change product settings to improve a result.

Each process creates and cleans up a disposable database. It signs in with the local sandbox account, uploads manuals in stable order, and resolves actual version and chunk IDs through the passages API. The request includes only a question and collection ID. Process-local timing wrappers delegate to the product, observe the same ranked hits used by the answer generator and restore the original functions. Use a dedicated serial process. A second search is unnecessary.

Under `.cache/atlas-eval/<run-id>/`, metadata binds the evaluator, configuration, corpus, review checksum and source catalog. Numbered read-only events capture warm-up, start and committed output. Keep the complete directory. An exclusive writer lock and atomic file publication protect local resumption. A prior start without a commit becomes an interrupted attempt. Committed failures stay scored. Checksum chaining detects internal gaps or changes. An independent inventory is needed to detect tail truncation. These records do not provide tamper-proof storage.

Only generated examples are allowed. The journal omits HTTP headers, private credentials, raw prompts, internal exceptions and unrelated paths. It retains the validated product response including cited excerpts, ranked identifiers and text hashes. API errors, including rejected model drafts, retain their status and any available retrieval evidence.

## Time and resource boundaries

The clock starts immediately before the authenticated TestClient request. Retrieval covers the product selector including query embedding and database ranking. Generation covers prompt and schema construction plus the local chat call. The subsequent evidence checks fall outside that stage. Model loading and client overhead can contribute to elapsed time. End-to-end also includes routing, authorization, response validation and serialization. Do not add the sub-times to the total. Only a validated synchronous answer has a first-answer measurement. Dense has no reranking stage.

For each request the observer reads the embedding and chat responses once. It retains only Ollama's reported prompt counts, generated count and load durations in milliseconds. The chat prompt includes retrieved context. Counts can reflect caching. Missing counters stay null. A rejected draft may still use compute. Warm-ups are recorded separately. Indexing, the preflight checks and offline scoring fall outside these totals.

Use nearest-rank percentiles and report how many observations contribute to each timing and token sum. Model residency before a request is unknown. An Ollama load duration does not establish a cold start. The frozen machine capacity does not measure peak process memory. Energy, memory use and financial costs remain unmeasured. There is no per-request API invoice for the local service.
