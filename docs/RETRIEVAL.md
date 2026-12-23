# Local retrieval

The [development protocol](../experiments/dev/protocol.md) fixes the corpus, questions and decision rules. The [Dense snapshot](../experiments/results/dense.json) records a single pass with live embeddings and stable paragraph keys. Regenerate it in `.cache/dense.json` with `uv run --locked python -m experiments.baseline` after starting the local services. The benchmark creates its own temporary database.

## Candidate visibility

All paths select only indexed, active, non-deleted versions with stored vectors inside one collection. The optional `document_ids` array further restricts this scope before ranking. Omitting it selects the whole collection. An empty list selects nothing. Ascending filename (C collation), content digest, position and chunk ID resolve ties. Dense returns one minus exact cosine distance and checks the embedding identity before and after encoding.

## Keyword

PostgreSQL counts distinct matching terms across filename, section and text. An ASCII identifier containing digits or a connector has weight three and other terms have weight one. Hyphens, underscores and dots between alphanumeric runs stay inside a token. Parentheses are delimiters. A fixed regular expression tokenizes the passage and SQL parameters supply the lowercase query terms. Common English function words are dropped.

Each run of Han characters contributes distinct overlapping two-character substrings, or one character for a singleton. PostgreSQL tests these literally. This supports shared written terms but cannot translate, segment words reliably or recover synonyms. Zero overlap gives no result. This is weighted term overlap, without BM25 length normalization or corpus frequencies. It scans scoped passages and targets small local collections.

## Hybrid retrieval

RRF takes 10 candidates from each path. Each distinct (version ID, chunk ID) receives `1 / (60 + rank)` once per list in which it occurs. Ranks start at one. Sort the sum descending with the same stable tiebreakers. Truncate after fusion to the requested K (default 5). Raw cosine and term overlap never mix.

An empty list contributes nothing. Two empty lists return no results. A failed required path fails the request. A version replaced or deleted between the two reads causes HTTP 409. The answer validator checks every supplied source again after generation.
