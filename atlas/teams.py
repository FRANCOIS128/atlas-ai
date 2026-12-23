"""Authenticated workspace discovery and local membership management."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select

from atlas.auth import NAME, current_session
from atlas.collections import DB, Name
from atlas.database import Collection, DocumentGrant, Membership, User, Workspace

router = APIRouter(prefix="/workspaces")
Key = Annotated[int, Path(ge=1, le=2147483647)]
Role = Literal["owner", "editor", "viewer"]


class Assignment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=NAME)
    role: Role


class Member(Assignment):
    user_id: int


class Team(Name):
    id: int
    role: Role
    revision: int


def require_login(db):
    actor = db.info["actor"]
    if current_session(db, actor) is None:
        raise HTTPException(401, "Session ended.")
    return actor.user_id


def managed(db, workspace_id, *, write=False):
    # Lock first so a waiting writer rechecks both access and the remaining owner count.
    workspace = db.get(Workspace, workspace_id, with_for_update={"read": not write})
    membership = db.get(Membership, (workspace_id, require_login(db)))
    if not workspace or not membership or not membership.active or membership.role != "owner":
        raise HTTPException(403, "Workspace owner required.")
    return workspace


def protect_owner(db, member):
    if member.active and member.role == "owner":
        another = db.scalar(
            select(Membership.user_id)
            .where(
                Membership.workspace_id == member.workspace_id,
                Membership.active,
                Membership.role == "owner",
                Membership.user_id != member.user_id,
            )
            .limit(1)
        )
        if another is None:
            raise HTTPException(409, "Assign another owner first.")


@router.get("", response_model=list[Team])
def workspaces(db: DB):
    return (
        db.execute(
            select(Workspace.id, Workspace.name, Membership.role, Workspace.revision)
            .join(Membership, Membership.workspace_id == Workspace.id)
            .where(Membership.user_id == require_login(db), Membership.active)
            .order_by(Workspace.id)
        )
        .mappings()
        .all()
    )


@router.post("", response_model=Team, status_code=201)
def create_workspace(body: Name, db: DB):
    user_id = require_login(db)
    workspace = Workspace(name=body.name)
    db.add(workspace)
    db.flush()
    db.add(Membership(workspace_id=workspace.id, user_id=user_id, role="owner"))
    db.add(Collection(workspace_id=workspace.id, name="Library"))
    result = Team(id=workspace.id, name=workspace.name, role="owner", revision=workspace.revision)
    db.commit()
    return result


@router.get("/{workspace_id}/members", response_model=list[Member])
def members(workspace_id: Key, db: DB):
    managed(db, workspace_id)
    return (
        db.execute(
            select(Membership.user_id, User.username, Membership.role)
            .join(User, Membership.user_id == User.id)
            .where(Membership.workspace_id == workspace_id, Membership.active)
            .order_by(User.id)
        )
        .mappings()
        .all()
    )


@router.post("/{workspace_id}/members", response_model=Member)
def assign(workspace_id: Key, body: Assignment, db: DB):
    workspace = managed(db, workspace_id, write=True)
    user_id = db.scalar(
        select(User.id).where(User.username == body.username, User.password_hash.is_not(None))
    )
    if user_id is None:
        raise HTTPException(404, "Unknown local account.")
    member = db.get(Membership, (workspace_id, user_id))
    result = Member(user_id=user_id, **body.model_dump())
    if member is None:
        db.add(Membership(workspace_id=workspace_id, user_id=user_id, role=body.role))
    else:
        if member.active and member.role == body.role:
            return result
        protect_owner(db, member)
        member.active = True
        member.role = body.role
    workspace.revision += 1
    db.commit()
    return result


@router.delete("/{workspace_id}/members/{user_id}", status_code=204)
def remove(workspace_id: Key, user_id: Key, db: DB):
    workspace = managed(db, workspace_id, write=True)
    member = db.get(Membership, (workspace_id, user_id))
    if not member or not member.active:
        raise HTTPException(404, "Unknown member.")
    protect_owner(db, member)
    db.execute(
        delete(DocumentGrant).where(
            DocumentGrant.workspace_id == workspace_id, DocumentGrant.user_id == user_id
        )
    )
    member.active = False
    workspace.revision += 1
    db.commit()
