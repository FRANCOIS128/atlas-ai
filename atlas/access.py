"""Workspace and document authorization for server-side requests."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from atlas.auth import current_session
from atlas.database import Document, DocumentGrant, Membership, Workspace, session_for

DB = Annotated[Session, Depends(session_for)]

router = APIRouter(prefix="/documents")


def role(db, write=False):
    actor = db.info.get("actor")
    if not actor:
        raise HTTPException(401, "Sign in required.")
    if not current_session(db, actor):
        raise HTTPException(401, "Session ended.")
    value = db.scalar(
        select(Membership.role).where(
            Membership.workspace_id == actor.workspace_id,
            Membership.user_id == actor.user_id,
            Membership.active,
        )
    )
    if not value or (write and value == "viewer"):
        raise HTTPException(403, "Workspace access denied.")
    return value


def visible(db, write=False):
    actor = db.info["actor"]
    grants = (
        select(DocumentGrant.document_id)
        .where(
            DocumentGrant.document_id == Document.id,
            DocumentGrant.workspace_id == Document.workspace_id,
            DocumentGrant.user_id == actor.user_id,
        )
        .correlate(Document)
    )
    if write:
        grants = grants.where(DocumentGrant.access == "write")
    entitled = (
        select(Membership.user_id)
        .where(
            Membership.workspace_id == Document.workspace_id,
            Membership.active,
            Membership.user_id == actor.user_id,
            (Membership.role == "owner") | Document.restricted.is_(False) | exists(grants),
        )
        .correlate(Document)
    )
    if write:
        entitled = entitled.where(Membership.role.in_(("owner", "editor")))
    return (Document.workspace_id == actor.workspace_id) & exists(entitled)


def authorize(db, document, write=False):
    if not db.scalar(select(Document.id).where(Document.id == document.id, visible(db))):
        raise HTTPException(404, "Unknown document.")
    if write and not db.scalar(
        select(Document.id).where(Document.id == document.id, visible(db, write=True))
    ):
        raise HTTPException(403, "Document is read only.")


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: int = Field(ge=1, le=2147483647, strict=True)
    access: Literal["read", "write"]


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    restricted: bool = Field(strict=True)
    grants: list[Grant] = Field(max_length=256)


def managed_document(db, document_id, lock=False):
    workspace = db.get(Workspace, db.info["actor"].workspace_id, with_for_update=lock)
    if role(db) != "owner":
        raise HTTPException(403, "Owner required.")
    doc = db.get(Document, document_id, with_for_update=lock)
    if not doc or doc.workspace_id != workspace.id or doc.deleted:
        raise HTTPException(404, "Unknown document.")
    return workspace, doc


@router.get("/{document_id}/permissions", response_model=Policy)
def permissions(document_id: int, db: DB):
    _, doc = managed_document(db, document_id)
    rows = db.scalars(
        select(DocumentGrant)
        .where(DocumentGrant.document_id == doc.id)
        .order_by(DocumentGrant.user_id)
    )
    return Policy(
        restricted=doc.restricted, grants=[Grant(user_id=g.user_id, access=g.access) for g in rows]
    )


@router.post("/{document_id}/permissions", response_model=Policy)
def set_permissions(document_id: int, body: Policy, db: DB):
    ws, doc = managed_document(db, document_id, lock=True)
    users = {g.user_id for g in body.grants}
    if len(users) != len(body.grants) or (users and not body.restricted):
        raise HTTPException(422, "Use unique grants on restricted documents only.")
    active = set(
        db.scalars(
            select(Membership.user_id).where(
                Membership.workspace_id == ws.id, Membership.active, Membership.user_id.in_(users)
            )
        )
    )
    if users != active:
        raise HTTPException(422, "Grant only to active members.")
    db.execute(delete(DocumentGrant).where(DocumentGrant.document_id == doc.id))
    doc.restricted = body.restricted
    db.add_all(
        [
            DocumentGrant(document_id=doc.id, workspace_id=ws.id, **g.model_dump())
            for g in body.grants
        ]
    )
    ws.revision += 1
    db.commit()
    return body
