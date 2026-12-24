# Independent evaluation protocol v1

Freeze this protocol and [the system manifest](../evaluation/freeze.json) before inspecting new labels. The product revision is `be70b83b435d5f25ebb14c71a4f254ddfd814f9b`. Compare systems only under the same protocol, corpus, label revision and measurement conditions.

## Admission and separation

- Phase 4 development cases informed strategy selection. Separate smoke manuals and questions exercise the harness. Neither contributes to holdout scores.
- Group new manuals by product and version family. Check for copied passages, near-duplicate questions and answer leakage across sets. Resolve flagged overlaps and ambiguous evidence before locking the set. Locate text evidence by the file SHA-256 and inclusive, one-based source lines. Group acceptable alternatives under the same required evidence item.
- Require a recorded human decision on every question, allowed scope, answerability, required fact, alternative and source location before locking the holdout. Retain review provenance bound to the reviewed content. Generated labels start pending. Without complete human confirmation and a locked revision, run smoke cases only and mark the report provisional.
- After locking, keep every case, including failures. Do not tune on holdout outcomes. Document proposed changes separately. A partial run must disclose missing IDs and cannot receive a final score.

## Execution

Use a fresh isolated database, an authenticated local account, the product upload and indexing path, and serial FastAPI TestClient requests to `POST /ask`. Supply only the question and its predeclared access scope. Never provide expected facts, relevance labels, passages selected by the evaluator or answer keys to the system. Capture the actual ranked inputs to this request. A second search could produce different evidence.

Retain Phase 4's exact cosine Dense default with K = 5. Phase 5 adds `workspace-grants-v1` filtering before ranking. Fusion and reranking are inactive. The manifest pins the processor, prompt, decoding, model identities, hardware and runtime settings. Allow 120 seconds per Ollama request. Run one unrelated, unscored warm-up per process and record its outcome. Process queries in fixed order with no automatic retry.

Bind each run to its configuration and dataset fingerprints. Persist each query atomically. Preserve interrupted attempts and their reasons. Resume only uncommitted queries with identical inputs and configuration. Count each committed result once, including errors. Preserve original records for replay without credentials, private documents or machine paths.

## Scoring

Report numerators, denominators and sample scope. A zero denominator gives an unavailable rate. Keep model responses, rule checks and human decisions in separate fields.

| Measure | Calculation |
| --- | --- |
| Recall@1, @3, @5 | For each answerable query, divide required evidence groups found in the first K ranks by all its required groups. Average over answerable queries. Duplicate hits and alternatives count at most once per group. |
| MRR@5 | Average the reciprocal of the first relevant one-based rank through five across answerable queries. A miss contributes zero. |
| Complete multi-document retrieval | Answerable questions requiring multiple documents with every group found by rank five, divided by all such questions. |
| Answer coverage | Count `answered` over all queries. Also report answered among answerable queries over all answerable queries. |
| Correct refusal | Count `insufficient_evidence` among unanswerable queries over all unanswerable queries. |
| False refusal | Count `insufficient_evidence` among answerable queries over all answerable queries. |

Missing ranks contribute zero retrieval credit. Retain observed ranks even if generation later fails. Track empty results separately from final status. Distinguish empty libraries, invalid citations, permission denials, timeouts and other service failures. Only an explicit `insufficient_evidence` result earns refusal credit.

Treat each nonempty answer line as one claim unit. Resolve its trailing `[n]` against the returned citations. Count uncited claims over all claim units, including unresolved markers. Check each returned citation against its ranked source, document, version, chunk ID, original location, excerpt and quoted text. Divide valid citations by all returned citations. A matching location alone cannot establish support.

For each required fact, check whether the answer contains any accepted literal alias, ignoring case and respecting numeric boundaries. Report matches over all required facts, including missed facts on failures. This lexical check can miss paraphrases and accept incorrect associations.

Review factual correctness and support from cited evidence separately. Include uncited claims in the review queue. For each axis report positive decisions over reviewed claims and reviewed claims over all claims. Track disagreements only where judgments can be paired. Blind reviewers to system identity and automated scores. Question wording, sources and output style can still reveal context. Keep missing judgments pending.

## Timing and resources

Measure elapsed retrieval, reranking when active, generation, first usable answer and end-to-end request time. Exclude setup, indexing and offline scoring. The synchronous API first yields usable content when a validated `answered` response returns. Progress events and failed or refused requests have no first-answer time. Retain failure durations where measured.

Report sample counts, failures and nearest-rank p50 and p95 for each measured stage, selecting sorted observation `ceil(p × n)` with one-based indexing. Separate the first measured query after each warm-up from subsequent requests. Flag groups below 20 observations. Initial model residency is unknown, so a first request cannot establish cold-start performance. Record Ollama token counts where available. Leave missing measurements, energy, memory and financial costs unmeasured unless independently observed. Local inference still consumes resources.
