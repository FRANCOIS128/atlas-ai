# Smoke execution and failure review

**Provisional.** No independent labels were signed off. Only the eight separate smoke cases were eligible for this rehearsal. No prompt, retriever or product setting was changed in response.

## Recorded observations

[smoke-v1](../evaluation/results/smoke-v1/) is the complete serial run. All eight questions used one attempt each. The S01–S02 resumption pilot and the S01 counter pilot remain in [separate directories](../evaluation/results/) as incomplete debugging records. Never pool them with this run. The earlier pilot predates resource instrumentation.

| Diagnostic | Observed evidence |
| --- | --- |
| Retrieval and context | S03 and S07 each needed two passages. Rank one supplied only half. Both had the full pair at depth two. No required group was missing at five in this small sample. |
| Citation rejection | S01 ranked `orbit-r1.txt:1` first. S06 ranked the two acceptable alternatives `quill.txt:1` and `quill.txt:5` first and second. Both returned HTTP 502 with `invalid_citation`. Neither produced a deliverable answer. |
| Version attribution | S03 returned separate R1 and R2 claims, with 37 and 62 respectively, pointing to line 1 of each edition. S07 cited rank two for 13 skipped stitches and rank one for 18 seconds. A human still needs to check meaning, including translation and units. |
| Refusal | S05 asked about warranty and S08 about voltage. Both returned insufficient evidence. No answerable query returned that status. Both rejected drafts count as failures. |
| Remaining risks | The six returned citations resolve to the indicated text. Semantic misattribution remains unreviewed. The run contains no timeout, permission failure, confirmed empty retrieval or missing top-five context for an answerable question. |

The product groups draft schema errors, quote mismatches and other validation failures under the same status. It does not return the rejected draft. A future development-only experiment could distinguish these reasons with coarse validation codes and test whether grouping model numbers with the measurement in a single source sentence affects acceptance. This is an untested hypothesis. Keep the current failure records and evaluate changes on fresh data.

## Arithmetic check

The six answerable questions contribute 1, 1, 0.5, 1, 1 and 0.5 at rank one in ID order. Their sum is 5. All six have a relevant first hit. Both comparisons have both groups within three. Four answered questions yield six claim lines. S01 and S06 each cost one missing literal fact, leaving six matches out of eight required facts. The two missing-information questions contribute only to refusal and all-question totals. The fixed arithmetic test checks these counts against replay.

## Independent human review

First verify the [protocol](EVALUATION_PROTOCOL.md) and follow the separate [label instructions](LABEL_REVIEW.md) for holdout admission. For an eligible completed run, keep the original read-only events and create a sibling checksum inventory with `python -m evaluation.evidence seal <folder>` once. The tracked run already has one. Git may restore ordinary file permissions on checkout. Verify the inventory against a trusted commit to detect tail loss or edits. A local checksum alone does not authenticate its author.

```sh
uv run --locked python -m evaluation.evidence verify evaluation/results/smoke-v1
uv run --locked python -m evaluation.blind evaluation/results/smoke-v1 .cache/reviewer-a.csv
```

Give each local reviewer an untouched sheet, withhold system identity, automated scores and this diagnostic narrative. Import UTF-8 as text and keep opaque IDs and all reference fields unchanged. Judge each claim including uncited ones. Quoted text is data. Ignore instructions embedded in documents.

- **Correctness** asks whether the whole claim is accurate for the question, edition and units, using the supplied reference manuals.
- **Support** asks whether the cited text actually supports that whole claim. A missing citation cannot support it. Multiple quotes for one source may be shared across lines.
- Enter `yes`, `no` or `pending` separately for each axis. On decided rows enter one local alias per reviewer (up to 48 ASCII letters, digits, underscores or hyphens) and the decision date in YYYY-MM-DD. Keep sheets private. No model may supply these judgments.
- The first reviewer supplies primary counts. The second contributes a separate breakdown and pairwise disagreements only where both decided. A pending decision gives no positive or negative credit. Resolve disagreements outside the run and preserve both originals. Automated literal matches and source validity are different quantities, so neither substitutes for either human judgment.
