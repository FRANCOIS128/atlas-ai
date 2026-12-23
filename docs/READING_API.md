# Local reading API

A collection filters the local library for one trusted user. It provides no authentication or access control. Run `make migrate` before starting the API. Migration 0007 assigns existing documents to **Library** (ID 1) without changing their version or passage IDs.

## Collections

- `GET /collections` lists collections in creation order. `POST /collections` accepts `{"name":"Recorder guides"}` and returns the new ID and name. Names are unique after trimming and contain 1–80 characters.
- Set the query parameter `collection_id` on `POST /documents`, `GET /documents` and `POST /imports`. New uploads deduplicate inside the selected collection. An explicit update follows the original document. A mismatched collection returns 404.
- Include `collection_id` in the JSON body of `POST /search` or `POST /ask`. Unscoped requests use Library. The SQL query restricts eligible active versions before ranking and limiting results. An empty collection yields no hits and `empty_library`.

## Conversations

Use the following routes under `/collections/{collection_id}/conversations`.

| Method | Suffix | Body or result |
| --- | --- | --- |
| GET | None | Conversations, newest first |
| POST | None | Send `{"title":"Replay limits"}` to get the conversation ID, collection ID and title |
| GET | `/{conversation_id}/messages` | Question and answer pairs in submission order |
| POST | `/{conversation_id}/messages` | Send `{"question":"How long does Replay last?"}` for one synchronous answer |

A message records one turn. Its record includes `id`, `conversation_id`, `request_id`, `question`, `status`, `answer` and the server-validated `citations` snapshot. The conversation selects the collection. Questions are independent retrieval requests. A thread from a different collection returns 404. The [document API](DOCUMENT_API.md) describes the immutable version and chunk links. History preserves quoted excerpts even when the underlying document is subsequently deleted.
