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
