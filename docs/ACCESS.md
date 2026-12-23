# Local workspace policy

This policy applies to one loopback installation. Keep the API, worker and reader offline during an upgrade. Team use requires the complete enforcement and regression checks in Phase 5.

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

Workspace 1 contains the original collections. Existing document, version, chunk, message and job identifiers remain unchanged. Composite foreign keys bind each document to its collection, version to document, job to version and actor, and conversation to collection and author in the same workspace. Messages inherit their thread and chunks inherit their version. Pending original uploads are rollback markers and have no public route. A retained inactive membership preserves attribution. Restore from backup when rolling back populated team data.
