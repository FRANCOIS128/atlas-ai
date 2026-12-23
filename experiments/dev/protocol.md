# Atlas development protocol v1

This is the development collection only. No holdout examples, production queries or user documents enter this experiment. The original manuals, query text and relevance labels were authored with AI assistance. Labels were assigned from the source paragraphs before retrieval and checked mechanically. They have no independent human adjudication. They identify supporting text, never an answer supplied to a model.

## Collection

Treat published editions as separate, concurrently available manuals. A later upload replacing a given file is a different lifecycle operation. Keep only active, indexed, non-deleted versions in the selected collection. Each query specifies the allowed manual stems before ranking. All paths see the same scope. No fallback to other collections is allowed.

A reference such as `reed1:3` identifies the SHA-256 for `manuals/reed1.txt` in the manifest plus physical line 3 (one-based). Each nonempty line is one short paragraph. Require a one-to-one match on import using the immutable bytes, line bounds and original text. Database IDs are temporary. Order equal scores by filename, fingerprint and chunk position, with ID only as a last resort for indistinguishable records.

## Locked comparison

- K = 1, 3 and 5. Return at most five for scoring. Dense uses exact pgvector cosine with the existing Qwen3 query instruction. Keyword uses PostgreSQL lexical ranking. Neither may access relevance labels.
- Use the first 10 results of each route for reciprocal rank fusion with c = 60, one-based ranks. Rerank only the first 10 fused candidates with a local multilingual relevance model. Record the model revision and limits before comparison. Never feed gold evidence or answers to the reranker.
- For a workload sensitivity check only, measure the two lists at depth 20 versus 10. Keep c, rerank pool and K fixed. Exclude this diagnostic from selection.
- Score each distinct relevant passage once. A duplicate costs a rank. Macro Recall@K is the mean fraction of gold evidence found. Hit@K credits any hit. MRR@5 uses the reciprocal of the first relevant rank or zero. All@5 uses only questions with multiple relevant passages and credits finding them all. Report no-answer candidate counts separately. They have no retrieval denominator. No answer generation is timed or scored.
- Use one isolated import and a single sequential client. Record first-use per route separately (one request, after indexing, model and OS caches potentially hot). Warm each route once more. Then run three full passes, rotating strategy order across questions. No application embedding or result cache. Record total wall time and components in milliseconds, including model calls and SQL, excluding setup and scoring. Report nearest-rank p50 and p95 over all timed questions including negatives. Keep first-use and warmup out of these percentiles. Average quality over the three measured passes. Save raw ranks, timings and failures. Count failed requests as empty. Mark a missing model unmeasured and never count a degraded response as a successful rerank.

## Default decision

Dense is the reference. A replacement must gain at least 0.02 absolute macro Recall@5, lose at most 0.02 MRR@5, preserve or improve All@5, have no errors or fallbacks and stay within both 350 ms p95 and Dense p95 plus 150 ms. Compare unrounded values. Among qualifiers choose highest Recall@5, then highest MRR@5, then lowest p95, then name. If none qualifies keep Dense. A failed reference invalidates selection. Report per-type changes and failures even when the default stays unchanged. This small development comparison cannot establish generalization.
