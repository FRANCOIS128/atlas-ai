# Local retrieval

The [development protocol](../experiments/dev/protocol.md) fixes the corpus, questions and decision rules. The [Dense snapshot](../experiments/results/dense.json) records a single pass with live embeddings and stable paragraph keys. Regenerate it in `.cache/dense.json` with `uv run --locked python -m experiments.baseline` after starting the local services. The benchmark creates its own temporary database.

## Runtime selection

All [reading API paths](READING_API.md#retrieval-options) use the same resolver. The request can override `ATLAS_RETRIEVAL_STRATEGY` (default `dense`). Set `ATLAS_FORCE_DENSE=true` and restart the API to force Dense on every new request. An overridden strategy reports `forced_dense`. Remove the switch and restart to restore normal selection. Existing conversation snapshots never change. These switches have no effect on the explicit routes in the comparison harness.

If optional scoring fails, the reader identifies the RRF fallback. The API distinguishes `model_unavailable`, `reranker_error` and `invalid_scores`. Check the local installation with `make reranker`, then restart the API. A failure in a required path, a changed source or an invalid citation cannot be promoted into a verified answer by switching strategies.

## Candidate visibility

All paths select only indexed, active, non-deleted versions with stored vectors inside one collection. The optional `document_ids` array further restricts this scope before ranking. Omitting it selects the whole collection. An empty list selects nothing. Ascending filename (C collation), content digest, position and chunk ID resolve ties. Dense returns one minus exact cosine distance and checks the embedding identity before and after encoding.

## Keyword

PostgreSQL counts distinct matching terms across filename, section and text. An ASCII identifier containing digits or a connector has weight three and other terms have weight one. Hyphens, underscores and dots between alphanumeric runs stay inside a token. Parentheses are delimiters. A fixed regular expression tokenizes the passage and SQL parameters supply the lowercase query terms. Common English function words are dropped.

Each run of Han characters contributes distinct overlapping two-character substrings, or one character for a singleton. PostgreSQL tests these literally. This supports shared written terms but cannot translate, segment words reliably or recover synonyms. Zero overlap gives no result. This is weighted term overlap, without BM25 length normalization or corpus frequencies. It scans scoped passages and targets small local collections.

## Hybrid retrieval

RRF takes 10 candidates from each path. Each distinct (version ID, chunk ID) receives `1 / (60 + rank)` once per list in which it occurs. Ranks start at one. Sort the sum descending with the same stable tiebreakers. Truncate after fusion to the requested K (default 5). Raw cosine and term overlap never mix.

An empty list contributes nothing. Two empty lists return no results. A failed required path fails the request. A version replaced or deleted between the two reads causes HTTP 409. The answer validator checks every supplied source again after generation.

## Optional local reranking

Run `make reranker` with curl available to install the locked optional Python dependencies and download the pinned [multilingual cross-encoder](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/tree/1427fd652930e4ba29e8149678df786c240d8825). Where the Hub is unreachable, use `uv sync --locked --extra rerank` and `uv run --locked --extra rerank python -m scripts.fetch_reranker --host hf-mirror.com`. Both paths verify the same SHA-256 values in [the loader](../atlas/rerank.py) against the official [tokenizer](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/blob/main/tokenizer.json) and [ARM64 int8 weights](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/blob/main/onnx/model_qint8_arm64.onnx). Files stay in `.cache/rerank/`. The serving path never downloads models.

The model scores up to 10 fused passages in one CPU batch with four intra-op threads. Each pair contains the query and a newline-separated filename, section and passage. Longest-first truncation limits the pair to 256 tokens including special tokens. The batch pads to its longest sequence. Sort raw logits descending. Scores have meaning only within the selected strategy. The process retains the loaded model and tokenizer. Restart it after replacing the artifacts.

Missing files or dependencies, provider errors and invalid scores keep the fused order and report a degradation reason. An empty pool requires no inference. The final publication check runs after scoring.

## Workspace filtering in Phase 5

The access policy for new runs is `workspace-grants-v1`. Compared with the Phase 4 snapshot, both SQL paths now require a signed-in actor, the selected workspace, active membership and document visibility before ordering or limiting candidates. The collection, active indexed version, live document and optional document filter still apply. A scope with no visible index is empty even if it contains restricted manuals. Model discovery uses that same scope.

Dense cosine, Keyword scoring, depth 10, c = 60, the cross-encoder and K remain unchanged. Only visible candidate text goes into the cross-encoder. The service checks the union before inference and rejects changes during scoring. Synchronous and streamed answers carry the same actor through server-side database sessions. The benchmark signs in to its own isolated library. The original timings describe the earlier filter and exclude Phase 5 permission checks.

Run `uv run --locked pytest -q tests/test_candidate_access.py` with local services active. A synthetic marker distinguishes twelve hidden, higher-ranking paragraphs from a single visible passage. The tests inspect SQL results and both model inputs and exercise revocation between ranking stages.
