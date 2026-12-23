# Local workspace policy

This policy applies to one loopback installation. Keep the API, worker and reader offline during an upgrade. Review the [permission regression report](PERMISSION_CHECKS.md) before sharing a library. This design assumes trusted local operators.

## Access matrix

Every operation requires an active membership in the target workspace. An account without one has no access to its resources. Collections organize a workspace and cannot widen or narrow its permissions. A document can further restrict members. Workspace owners retain access to every document for administration. Other members need an explicit grant on restricted documents. A grant can only reduce the role ceiling.

| Operation | Owner | Editor | Viewer |
| --- | --- | --- | --- |
| List collections | Yes | Yes | Yes |
| Read, search, ask, open versions and download | All documents | Visible documents | Visible documents |
| Create a private conversation and reopen it | Own only | Own only | Own only |
| Create collections and upload new documents | Yes | Yes | No |
| Replace, index, retry or delete | Yes | Writable documents | No |
| Restrict a document or change grants | Yes | No | No |
| Manage roles or remove members | Yes, preserve one active owner | No | No |

An unrestricted document inherits the workspace role. A read grant permits reading only. A write grant requires an Editor or Owner to change the document. Membership removal invalidates access even with a grant. Only the author can read a conversation. Historical evidence remains subject to current access. An import belongs to the member who submitted it and to the workspace containing its version.

## Upgrade from a personal library

Back up the database and original files locally first. Stop writers. Choose a local username of 3 to 48 lowercase ASCII letters, digits, underscores or hyphens, starting with a letter or digit. Run the following once, replacing the example name with the intended custodian.

```sh
uv run --locked alembic -x legacy_owner=local-steward upgrade head
uv run --locked alembic check
```

Migration 0009 refuses to assign a populated library without an explicit name. An empty installation without a specified owner has zero accounts and zero memberships. The named account starts without a password and cannot authenticate until provisioned locally. No first-login claim exists.

Workspace 1 contains the original collections. Existing files inherit workspace access. Restrict them before adding anyone, or keep Personal private and start a new workspace. Existing document, version, chunk, message and job identifiers remain unchanged. Composite foreign keys bind each document to its collection, version to document, job to version and actor, and conversation to collection and author in the same workspace. Messages inherit their thread and chunks inherit their version. Pending original uploads are rollback markers and have no public route. A retained inactive membership preserves attribution. Restore from backup when rolling back populated team data.

## Accounts and sessions

After the migration, run the provisioning command locally. Supply the exact username selected at migration. For example, run `uv run --locked python -m scripts.account local-steward`. For an unassigned empty library use `uv run --locked python -m scripts.account local-steward --personal-owner` once. Use the first form for other accounts. An operator cannot overwrite a provisioned account or claim an assigned library with this command. A new account has no membership. There is no public enrollment or email delivery.

Use a private terminal. The password prompt accepts 12 to 256 characters and stores an Argon2id hash. Account creation and normal login never take a password on the command line. The API uses these routes.

| Request | Result |
| --- | --- |
| `POST /auth/login` with JSON fields `username` and `password` | Identity and a fresh host-only HttpOnly cookie. Replaces the session presented in the request. |
| `GET /auth/me` | Current account ID and username. Refresh this after a page reload. |
| `POST /auth/logout` | Revokes the presented session in PostgreSQL and expires its cookie. |

All writes including login require `X-Atlas-CSRF: 1`. The Next proxy checks Origin against the loopback host before forwarding requests. Browsers must use the same origin and send the custom header. Direct scripts without an Origin header must still send the custom header and maintain a private cookie jar. The API does not enable cross-origin requests. Invalid credentials and expired sessions return 401, permission or origin failures return 403 and storage or database outages return 503. Five failed attempts on one username or 40 total within one minute trigger 429.

Each random 256-bit token expires after eight hours. Only its SHA-256 digest is stored. The server checks the session on requests, sends Cache-Control no-store and suppresses validation input echoes. Cookies use SameSite Strict on the local HTTP loopback origin. Cookie scope spans ports, so trust all services on that host and use a dedicated browser profile. Never expose this HTTP setup to a network. A hosted design would need HTTPS, Secure cookies, host isolation and a separate threat review. See the OWASP guidance on [sessions](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), [CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) and [password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).

## Workspace and grant API

`GET /workspaces` lists the signed-in account's active memberships. `POST /workspaces` with `{"name":"Field guides"}` creates an independent workspace with an owner and a Library collection. Send its ID in `X-Atlas-Workspace` on library, conversation and document requests. The header selects a workspace and grants no access. Omission selects workspace 1 for existing single-library scripts. Use `GET /collections` to discover the correct collection IDs within the selected workspace.

Only active owners can list `GET /workspaces/{id}/members`, add or change a local account with `POST /workspaces/{id}/members` and remove it with `DELETE /workspaces/{id}/members/{user_id}`. A POST body such as `{"username":"operator","role":"editor"}` names an already provisioned user. No invitation leaves the machine. The workspace row serializes changes to prevent two owners from concurrently removing the last owner.

`GET /documents/{id}/permissions` reads the owner-managed policy. POST to the same path to replace the policy. For example, `{"restricted":true,"grants":[{"user_id":7,"access":"read"}]}` permits only the owners and active member 7. A restricted document with an empty grant list is owner-only. Use `{"restricted":false,"grants":[]}` to restore normal membership access. Removing a member clears grants. Hidden resources are omitted from lists. Direct lookups return 404 for hidden documents and 403 for visible but forbidden edits. Conversation lists and message operations also check authorship.

## Revocation and history

Each new message tracks every input document. A model can draw on a passage without citing it. The API checks access to that full set before returning history, replaying an ID, processing a retry, or sending the validated stream result. Losing one source hides the whole thread, including the title. Messages created before migration 0012 have incomplete provenance and remain available only to their author as an active owner. The snapshots stay in the local database. Access to a new edition cannot redirect an old locator.

The file route is an authenticated API proxy. It reads from private storage and rechecks access before returning bytes. It never issues a reusable download URL. API and reader proxy responses use `Cache-Control: no-store`. Atlas has no shared answer or query-result cache. Model weights are reusable across calls and contain no Atlas answer cache.

An import retains the submitter's identity after logout. The worker checks current write access before and after object reads, before embedding batches and at publication. Publication locks the workspace and document, and commits the active version and ready state together. A revoked submitter leaves a failed job without an automatic retry. An authorized editor or owner can retry the failed job under their own identity. Deleted documents stay deleted.

Revocation protects future requests and suppresses pending delivery when a final check finds a change. A model invocation that already started may finish locally. The server cannot recall bytes already delivered to a browser, saved downloads, screenshots or content already sent to a local model. Stop the old unauthenticated server before using any real team library.

## Reader sessions

The browser starts with `GET /auth/status`. It receives a user ID and username or a null user. An anonymous visit never returns library content. Requests carry the selected workspace and an expected account ID in `X-Atlas-Account`. If a different login replaced the shared cookie in another tab, the server rejects the stale request with 401. These IDs give no authority on their own.

The reader refreshes membership on focus and about every three seconds while active. A workspace revision change remounts the view and aborts old fetches, streams and uploads. Background tab throttling, network time and pending model calls can extend the time until the screen clears. The API checks access independently on each request. Tabs share sign-in and logout notifications. Workspace choice is per tab. Only numeric collection and conversation selections are remembered across reloads under account and workspace specific keys.

`GET /collections/{collection_id}/writable-documents` returns document IDs the signed-in editor can modify, including pending imports. The UI hides unavailable actions. The API checks every write even if a client ignores that list.
