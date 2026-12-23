"""Store a complete verified answer and its source snapshot with each question."""

from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from atlas.answers import Answer, Question, ask
from atlas.collections import DB, require_collection
from atlas.database import Conversation, Message
from atlas.retrieval import Options

router = APIRouter(prefix="/collections/{collection_id}/conversations")


class Title(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00]+$")


class Thread(Title):
    id: int
    collection_id: int


class Turn(Options):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=800, pattern=r"^[^\x00]+$")


class Entry(Answer):
    id: int
    conversation_id: int
    request_id: str
    question: str


def require_thread(db, collection_id, conversation_id):
    thread = db.get(Conversation, conversation_id)
    actor = db.info["actor"]
    if (
        thread is None
        or thread.collection_id != collection_id
        or thread.owner_id != actor.user_id
        or thread.workspace_id != actor.workspace_id
    ):
        raise HTTPException(404, "Unknown conversation in this collection.")
    return thread


@router.get("", response_model=list[Thread])
def conversations(collection_id: int, db: DB):
    require_collection(db, collection_id)
    return db.scalars(
        select(Conversation)
        .where(
            Conversation.collection_id == collection_id,
            Conversation.owner_id == db.info["actor"].user_id,
        )
        .order_by(Conversation.id.desc())
    ).all()


@router.post("", response_model=Thread, status_code=201)
def create(collection_id: int, body: Title, db: DB):
    require_collection(db, collection_id)
    thread = Conversation(
        collection_id=collection_id,
        title=body.title,
        owner_id=db.info["actor"].user_id,
        workspace_id=db.info["actor"].workspace_id,
    )
    db.add(thread)
    db.commit()
    return thread


@router.get("/{conversation_id}/messages", response_model=list[Entry])
def history(collection_id: int, conversation_id: int, db: DB):
    require_thread(db, collection_id, conversation_id)
    return db.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id)
    ).all()


@router.post("/{conversation_id}/messages", response_model=Entry)
def send(collection_id: int, conversation_id: int, body: Turn, request: Request, db: DB):
    require_thread(db, collection_id, conversation_id)
    result = ask(
        Question(question=body.question, collection_id=collection_id, **body.options()), request, db
    )
    if not isinstance(result, Answer):
        return result
    message = Message(
        conversation_id=conversation_id,
        question=body.question,
        request_id=str(uuid4()),
        **result.model_dump(),
    )
    db.add(message)
    db.commit()
    return message
