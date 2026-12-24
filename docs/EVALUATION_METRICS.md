# Auditing the scoring rules

Run `uv run --locked python -m evaluation.metrics .cache/atlas-eval/practice` after the [local runner](EVALUATION_RUNNER.md). The output contains the missing IDs, a keyed record for every committed question and aggregate rates with explicit numerators and denominators. A partial journal describes only completed records. Do not accept it as a full evaluation.

The [frozen protocol](EVALUATION_PROTOCOL.md) defines the measures. A retrieval numerator can be fractional because it sums query-level fractions. An empty denominator returns null. A repeated passage occupies its original rank but earns no additional group credit. Invalid hits retain their slot and earn no credit. A multi-document question requires evidence that cannot be covered by a single file even using the allowed alternatives.

## Hand check

The controlled test has three answerable questions. The first requires groups A and B. Its five ranks are a distractor, A, a duplicate of A, an alternative for A, and B. The second has no results and refuses. The third retrieves B alone at rank one and times out during generation. Four additional unanswerable questions produce one explicit refusal, one permission denial, one invalid citation and one empty library.

| Measure | Numerator | Denominator |
| --- | ---: | ---: |
| Recall at 1 | 0.5 | 3 |
| Recall at 3 | 1 | 3 |
| Recall at 5 | 1.5 | 3 |
| MRR at 5 | 1.5 | 3 |
| Complete multi-document retrieval | 1 | 2 |
| Coverage | 1 | 7 |
| Correct refusal | 1 | 4 |
| False refusal | 1 | 3 |

The timeout keeps its earlier rank credit. A failure before any recorded hit is reported separately from a confirmed empty result. Literal checks omit trailing citation numbers. A valid citation verifies a source link and quote, while factual correctness and evidence support still require independent human judgments. Unresolved and missing citation markers count against all claim lines.
