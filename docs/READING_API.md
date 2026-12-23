# Local reading API

A collection filters the local library for one trusted user. It provides no authentication or access control. Run `make migrate` before starting the API. Migration 0007 assigns existing documents to **Library** (ID 1) without changing their version or passage IDs.

## Collections

- `GET /collections` lists collections in creation order. `POST /collections` accepts `{"name":"Recorder guides"}` and returns the new ID and name. Names are unique after trimming and contain 1–80 characters.
- Set the query parameter `collection_id` on `POST /documents`, `GET /documents` and `POST /imports`. New uploads deduplicate inside the selected collection. An explicit update follows the original document. A mismatched collection returns 404.
- Include `collection_id` in the JSON body of `POST /search` or `POST /ask`. Unscoped requests use Library. The SQL query restricts eligible active versions before ranking and limiting results. An empty collection yields no hits and `empty_library`.

## Restore import progress

Use `GET /imports?collection_id=1` on page load and when changing collections. Omitting the collection selects Library. An unknown collection returns 404. Results follow document ID order and include at most one job per live document. The API selects each document’s newest version first. A newer synchronous version with no job hides earlier jobs.

Each row contains the [job progress fields](DOCUMENT_API.md) plus the submitted `filename` and version `number`. Use `document_id` to pair the job with the document list. A failed or pending update can appear here while `GET /documents` still shows the previous searchable version. Poll `GET /imports/{job_id}` for changes. The individual progress response keeps its original fields.

## Conversations

Use the following routes under `/collections/{collection_id}/conversations`.

| Method | Suffix | Body or result |
| --- | --- | --- |
| GET | None | Conversations, newest first |
| POST | None | Send `{"title":"Replay limits"}` to get the conversation ID, collection ID and title |
| GET | `/{conversation_id}/messages` | Question and answer pairs in submission order |
| POST | `/{conversation_id}/messages` | Send `{"question":"How long does Replay last?"}` for one synchronous answer |

A message records one turn. Its record includes `id`, `conversation_id`, `request_id`, `question`, `status`, `answer` and the server-validated `citations` snapshot. The conversation selects the collection. Questions are independent retrieval requests. A thread from a different collection returns 404. The [document API](DOCUMENT_API.md) describes the immutable version and chunk links. History preserves quoted excerpts even when the underlying document is subsequently deleted.
