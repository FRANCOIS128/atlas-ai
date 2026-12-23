# Document API

Use the [local setup](../README.md) and run a worker for background imports. The API serves one trusted local user. See [OpenAPI](http://127.0.0.1:8000/docs) for the full schemas. All IDs and responses below are illustrative. Use the IDs returned by your own requests.

## Submit and track an import

Send one multipart field named `file`. For an update, supply the **document ID** in the query string and your own revised file.

```sh
api=http://127.0.0.1:8000
curl -sS -F file=@examples/finch.md "$api/imports"
curl -sS "$api/imports/7"
curl -sS -F file=@finch-v2.md "$api/imports?document_id=41"
```

`POST /imports` returns HTTP 202 with a job snapshot. Its `id` identifies the job. Inspect the body even on 202 because dispatch can fail or an existing job can already be complete.

```json
{
  "id": 7, "document_id": 41, "version_id": 82,
  "status": "processing", "step": "embedding", "attempts": 1,
  "chunk_count": 2, "retryable": true, "error": null, "ocr_pages": []
}
```

Poll `GET /imports/{job_id}` while `queued` or `processing`. The count includes stored chunks before publication. During transient failures, `step=backoff` signals automatic retries with delays of 2 and 4 seconds.

- **Ready** — Refresh `GET /documents` to identify the active version. A late job may report `ready` with `step=superseded`. The previous active version stays searchable during updates and after a failed update.
- **Failed** — Show `error`. For `step=dispatch`, restore Redis. For a retryable failure or interrupted worker, restore the service and send `POST /imports/{job_id}/retry` without a body. Poll the same job. If `retryable` is false, correct the file and submit a new version.

An independent upload matches a live document by its initial filename and byte fingerprint. Within a document, identical bytes, input format and reader revision reuse the version. Changing TXT to Markdown or vice versa selects another reader even if the bytes are unchanged. Renaming within a format preserves the version. Repeating an asynchronous submission returns the existing job, including a failed one.

## Synchronous compatibility

`POST /documents` and `POST /documents/{document_id}/versions` accept the same file field and wait for indexing. `POST /documents/{document_id}/index` retries indexing the newest version if it has no pending background job. A 409 for an unfinished background import directs the caller to its job.

If either upload endpoint returns 503 for an object write or the connection drops before a response, restore MinIO and repeat the upload with the same file, format and document target. A committed version keeps its ID. An interrupted write is cleaned up on API restart or the next upload. Use the job retry endpoint if you already received a job ID.

The returned record contains `id` (document), `version_id`, `number`, `filename`, `model`, `ocr_pages` and `status` (`pending`, `indexed` or `failed`). `GET /documents` lists active versions or the newest attempt if none is active. `GET /documents/{document_id}/versions` lists the history. Only active indexed versions participate in search.

## Follow a citation

```sh
curl -sS "$api/search" -H 'Content-Type: application/json' \
  -d '{"query":"What does Replay save?","top_k":3}'
curl -sS "$api/ask" -H 'Content-Type: application/json' \
  -d '{"question":"What does Replay save?"}'
curl -sS "$api/documents/41/versions/82/chunks/12"
```

`POST /search` and `POST /ask` accept up to 800 characters and an integer `top_k` from 1 to 10, default 5. Search returns ranked hits with `text` and `score`. Successful answers carry `status=answered`, `answer` and `citations`. The statuses `empty_library` and `insufficient_evidence` have no citations.

Match each answer marker to its `source_id` within that answer. Keep `document_id`, `version_id` and `chunk_id` together. Fetch `GET /documents/{document_id}/versions/{version_id}/chunks/{chunk_id}` to compare the citation's `excerpt` with the passage's `text`. Its `id` is the chunk ID. `GET /documents/{document_id}/versions/{version_id}/file` downloads the original bytes. `GET /documents/{document_id}/chunks` follows the current version only.

| Source | One-based location |
| --- | --- |
| UTF-8 TXT or Markdown | Inclusive `line_start` and `line_end` |
| Text PDF | Physical `page` in file order, regardless of printed labels |
| DOCX | Heading path in `section` and `block` counting body paragraphs, headings, empty paragraphs and simple table rows |

Unused location fields are null. Long blocks may span chunks. Show filenames, sections and excerpts as untrusted text.

## Errors and deletion

Uploads are limited to 1 MiB, 500 PDF pages and 32 MiB expanded DOCX content. Handle 413 by splitting the file. Check the format for 415 or 422. PDF pages without text appear in `ocr_pages`. A fully textless PDF fails because OCR is unavailable. For 502, 503 or 504, inspect the model or storage error before retrying. For HTTP 409 with `status=source_changed`, repeat the question against the current library. A source changed or disappeared during generation and the draft was discarded. A model mismatch also returns 409 and requires restoring the indexed embedding model.

`DELETE /documents/{document_id}` hides the document and invalidates its historical links. If `cleanup_pending` is true, restore MinIO and repeat the same DELETE. A missing or mismatched reference returns 404. A deleted source or unavailable original file returns 410. Never substitute a newer version for an unavailable source.
