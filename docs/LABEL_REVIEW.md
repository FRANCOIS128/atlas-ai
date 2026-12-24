# Reviewing independent questions

The product and [evaluation protocol](EVALUATION_PROTOCOL.md) were frozen before writing these new, fictional English manuals. The questions and proposed labels were authored by coding agents. No label is human-confirmed at publication. All versions of one family belong to one split. Two editions are separate active files for comparison. Each question allows access to every manual in its own split. No evidence filter is derived from the expected answer.

[Materials](../evaluation/materials.json) records the revision and file hashes. In each JSONL record, facts and evidence are parallel arrays. Each fact accepts one of its literal aliases. Its evidence group accepts any of the listed passages. Each locator combines the named file's recorded SHA-256 with its one-based line. A missing question has no required facts or evidence. Treat it as a proposed absence across the entire split.

## Local workflow

Run these commands at the project root. Keep decisions in the ignored local cache.

```sh
uv run --locked python -m evaluation.data audit
uv run --locked python -m evaluation.data export
```

Open `.cache/labels.csv` as UTF-8 with all columns imported as text. The table includes the proposed facts, evidence text and source lines. Review only the original manuals, development overlap flags and proposed labels. Do not consult model outputs.

1. Confirm the scope, language, edition, wording and answerability. For a proposed refusal, search all permitted manuals for an answer.
2. Compare each expected fact, unit, alternative and location against the original. Check both sides of a comparison or conflict. Reject ambiguous formulations. Check that the question does not supply its own answer.
3. Review any overlap flags, translations and paraphrases manually. The automated comparison screens copied text, question trigrams and distinctive aliases against development evidence. Shared numbers alone do not establish leakage. A clean scan cannot prove semantic independence.
4. Enter `confirmed` in decision only for a row personally checked. Supply a stable local reviewer alias and an ISO date (YYYY-MM-DD). Record concerns under notes and leave disputed rows pending. Preserve other columns exactly. These local attestations are not verified identities.
5. Resolve review issues in a separately versioned dataset before scoring. Any change to the bank invalidates the old review. Never revise labels to improve a model's score.

When every row has a genuine confirmation, save the CSV and run the command below.

```sh
uv run --locked python -m evaluation.data lock
```

The importer rejects changed, missing, duplicate or pending records. It writes a read-only, checksummed `.cache/labels.lock` without overwriting a prior file. Reconfirm the original corpus and protocol before using that lock. Keep reviewer information private. Smoke questions are reserved for testing the tools and never enter independent results.
