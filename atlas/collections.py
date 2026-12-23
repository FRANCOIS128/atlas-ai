"""Local reading filters. Collections do not grant or restrict access."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from atlas.access import role, visible
from atlas.database import Collection, Document, session_for

router = APIRouter(prefix="/collections")
DB = Annotated[Session, Depends(session_for)]


class Name(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=80, pattern=r"^[^\x00-\x1f]+$")


class CollectionInfo(Name):
    id: int


def require_collection(db, collection_id):
    collection = db.get(Collection, collection_id)
    actor = db.info.get("actor")
    if collection is None or (actor and collection.workspace_id != actor.workspace_id):
        raise HTTPException(404, "Unknown collection.")
    return collection


@router.get("", response_model=list[CollectionInfo])
def collections(db: DB):
    return db.scalars(
        select(Collection)
        .where(Collection.workspace_id == db.info["actor"].workspace_id)
        .order_by(Collection.id)
    ).all()


@router.post("", response_model=CollectionInfo, status_code=201)
def create(name: Name, db: DB):
    role(db, write=True)
    collection = db.scalar(
        insert(Collection)
        .values(name=name.name, workspace_id=db.info["actor"].workspace_id)
        .on_conflict_do_nothing()
        .returning(Collection)
    )
    if collection is None:
        raise HTTPException(409, "This collection name is already in use.")
    db.commit()
    return collection


@router.get("/{collection_id}/writable-documents", response_model=list[int])
def writable_documents(collection_id: int, db: DB):
    require_collection(db, collection_id)
    # An initial import can need a retry before it has an active version.
    return db.scalars(
        select(Document.id)
        .where(
            Document.collection_id == collection_id,
            Document.deleted.is_(False),
            visible(db, write=True),
        )
        .order_by(Document.id)
    ).all()
