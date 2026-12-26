# Local reading API

Sign in using [the local account flow](ACCESS.md#accounts-and-sessions) and select the workspace with `X-Atlas-Workspace`. Apply the [migration instructions](ACCESS.md#upgrade-from-a-personal-library) before starting the API. Collections group documents inside one workspace. Migration 0007 assigns existing documents to **Library** (ID 1) without changing their version or passage IDs.

## Collections

- `GET /collections` lists collections in creation order. `POST /collections` accepts `{"name":"Recorder guides"}` and returns the new ID and name. Names are unique after trimming and contain 1–80 characters.
- Set the query parameter `collection_id` on `POST /documents`, `GET /documents` and `POST /imports`. New uploads deduplicate inside the selected collection. An explicit update follows the original document. A mismatched collection returns 404.
- Include `collection_id` in the JSON body of `POST /search` or `POST /ask`. Unscoped requests use Library. The SQL query restricts eligible active versions before ranking and limiting results. An empty collection yields no hits and `empty_library`.

## Retrieval options

`POST /search`, `POST /ask`, conversation `POST /messages` and `POST /stream` share the following retrieval options. Use `query` for search and `question` elsewhere. A conversation supplies its own collection from the URL. Provide a fresh UUID for each new stream.

| Field | Behavior |
| --- | --- |
| `strategy` | One of `dense`, `keyword`, `rrf` or `rerank`. Omit or send null for the configured default. |
| `document_ids` | Up to 256 positive IDs intersected with the collection. Omitted or null means all visible documents. An empty list means none. |
| `top_k` | Integer between 1 and 10. Defaults to 5. |

For example, after importing both example manuals into Library, use the signed-in `atlas_request` helper from the [host API guide](LOCAL_GUIDE.md#run-the-api) for these requests. Replace the sample ID 7 with the intended local document ID.

```sh
api=http://127.0.0.1:8000
atlas_request -i "$api/search" -H 'Content-Type: application/json' -d '{"query":"Finch Replay","strategy":"keyword","document_ids":[7],"top_k":2}'
atlas_request "$api/ask" -H 'Content-Type: application/json' -d '{"question":"Compare the replay durations of Finch and Heron.","strategy":"rerank"}'
```

Search returns the original hit array. Read `X-Atlas-Retrieval` for the actual path and `X-Atlas-Degraded` for any fallback. Answers and final stream messages expose this information in `retrieval.used` and `retrieval.degraded`, alongside the request in `retrieval.options`. For example, a request for reranking with unavailable weights returns the following metadata when the base retrieval succeeds.

```json
{"options":{"strategy":"rerank","document_ids":null,"top_k":5},"used":"rrf","degraded":"model_unavailable"}
```

If generation or citation validation fails after retrieval, synchronous errors keep the original error body and include the retrieval headers. A failed embedding call ends a Dense or hybrid request. Keyword can still search indexed documents without Ollama. Generation still requires the chat model. With no eligible index, the answer status is `empty_library`. A keyword miss in a nonempty scope yields `insufficient_evidence`.

Migration 0008 keeps earlier history with null retrieval metadata. Interrupted turns may have only requested options. A retry in the reader uses the saved options and a fresh request ID. A null strategy follows the current default on a fresh request. Replaying the original ID never reruns retrieval.

## Answer language

`POST /ask` and the conversation endpoints `POST /messages` and `POST /stream` accept an optional top-level `ui_language` in the JSON body. Use `"en"` or `"zh-CN"`. Unsupported values return HTTP 422. Questions must contain 1–800 characters after trimming and cannot contain a null character.

The reader sends the interface language at submission. The server uses the language of the question when it can identify it. For example, `{"question":"How long does Replay last?","ui_language":"zh-CN"}` requests English. With `{"question":"R1 vs R2?","ui_language":"zh-CN"}`, the version codes alone give no clear language, so the server requests Chinese. The same rule determines the language of empty-library and insufficient-evidence replies.

Detection uses Han characters and English word patterns. It discounts quoted terms when surrounding text gives a language signal. Short or mixed-language questions can be ambiguous. Omit `ui_language` or send `null` for the original behaviour, which selects Chinese for any Han character and English otherwise.

The hint does not change the query, retrieval scope or source text. It is absent from `retrieval.options` and has no effect on `POST /search`. Switching languages during generation leaves the current request intact. Replaying a stream ID with a different hint returns the saved turn. Use a fresh UUID to ask again.

## Restore import progress

Use `GET /imports?collection_id=1` on page load and when changing collections. Omitting the collection selects Library. An unknown collection returns 404. Results follow document ID order and include at most one job per live document. The API selects each document’s newest version first. A newer synchronous version with no job hides earlier jobs.

Each row contains the [job progress fields](DOCUMENT_API.md) plus the submitted `filename` and version `number`. Use `document_id` to pair the job with the document list. A failed or pending update can appear here while `GET /documents` still shows the previous searchable version. Poll `GET /imports/{job_id}` for changes. The individual progress response keeps its original fields.

After a deletion, `GET /documents/cleanup-pending?collection_id=1` lists only deleted documents whose original files still need cleanup. Each entry contains the document `id` and `filename`. Repeat `DELETE /documents/{id}` for the selected entry after storage recovers. A successful cleanup removes only that entry. Deleted documents remain outside search throughout recovery.

## Conversations

Use the following routes under `/collections/{collection_id}/conversations`.

| Method | Suffix | Body or result |
| --- | --- | --- |
| GET | None | Conversations, newest first |
| POST | None | Send `{"title":"Replay limits"}` to get the conversation ID, collection ID and title |
| GET | `/{conversation_id}/messages` | Question and answer pairs in submission order |
| POST | `/{conversation_id}/messages` | Send `{"question":"How long does Replay last?"}` for one synchronous answer |

A message records one turn. Its record includes `id`, `conversation_id`, `request_id`, `question`, `status`, `answer` and the server-validated `citations` snapshot. The conversation selects the collection. Questions are independent retrieval requests. A thread from a different collection returns 404. The [document API](DOCUMENT_API.md) describes the immutable version and chunk links. Migration 0012 stores all documents supplied to the model as dependencies. Losing access to any one hides the entire thread, including its title, replay and cancel endpoints. A renewed grant can restore access. Earlier messages without complete provenance are limited to their author while that author remains an owner.

## Answer stream

Send a JSON POST to `/collections/{collection_id}/conversations/{conversation_id}/stream` using a fresh UUID for each new turn.

```json
{"request_id":"783a7191-7d86-47fb-9a15-9bb504149473","question":"请比较两份手册的回放时长。","ui_language":"en"}
```

Read the UTF-8 `text/event-stream` response with streaming fetch. Buffer incomplete characters, lines and events. A blank line terminates an event. The `id` joins the database message ID and the 1-based sequence for this response. The `event` and `data.type` match. The response ends after exactly one terminal event. Read to EOF and reject duplicate terminals, broken sequences or partial frames.

```text
id: 53:1
event: retrieval
data: {"type":"retrieval","message_id":53,"seq":1}

id: 53:2
event: generation
data: {"type":"generation","message_id":53,"seq":2}

```

- `retrieval` starts collection-scoped search. `generation` follows only when evidence is available. Neither event carries draft text.
- A terminal `revoked` event contains only `type`, `message_id` and `seq`. It ends delivery if the session, membership or access to a source has disappeared. Discard the transcript in the client and recheck the identity and workspace. No partial response is usable.
- Every other terminal event adds `data.message`, a complete history entry. `complete` covers `answered`, `empty_library` and `insufficient_evidence`. The model generates a whole draft. Its claims, excerpt locations and current source versions must pass the same checks as `POST /ask` before publication.
- `error` carries a failure such as `model_timeout`, `invalid_citation`, `source_changed` or `interrupted`. `cancelled` confirms a stopped turn. Failures have an empty answer and no citations. Invalid requests can return an ordinary HTTP error before streaming starts.
- To stop, abort the fetch and POST to `/collections/{collection_id}/conversations/{conversation_id}/messages/{request_id}/cancel`. The first terminal write wins. The local inference call may finish after the client stops. A cancelled turn cannot publish its draft.
- The API reserves a durable `interrupted` placeholder before streaming. Unfinished requests stay explicitly incomplete after a disconnect or server crash. On early EOF fetch history before retrying. A completed result might already have committed. Repeating the same request ID, question and retrieval options replays the current record in a single terminal event without rerunning the model. Changing the question, strategy, document ID list or limit on the same key returns 409. Legacy keys accept the original defaults only. To actually retry an interrupted or failed turn, submit the question with a new UUID.

## Resolve a saved source

For each citation, request `GET /documents/{document_id}/versions/{version_id}/chunks/{chunk_id}/context`. Keep the three IDs from the same message. The result has the historical version `number`, a `focus_id` equal to the requested chunk ID, and `passages` in reading order. It includes up to two adjacent chunks on either side, restricted to the cited physical page for PDF. Reject a mismatched version, locator or excerpt. HTTP 404 and 410 indicate an unavailable source. Never resolve it against the active version.

The `quotes` array contains distinct verbatim quotes verified for this source, in claim order. Older records default to an empty list. The reader highlights the exact quote when available, otherwise the entire stored passage. PDF location is based on the text layer and physical page. DOCX block ordinals include headings and empty paragraphs. Each neighboring passage carries its own section path. Show heading changes in reading order. Markdown and TXT use inclusive line numbers. Document text is rendered as text, including strings that resemble markup.
