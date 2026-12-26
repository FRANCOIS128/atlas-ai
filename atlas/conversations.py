"""Store a complete verified answer and its source snapshot with each question."""

from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from atlas.access import role, visible
from atlas.answers import Answer, Language, Question, ask
from atlas.collections import DB, require_collection
from atlas.database import Conversation, Document, Message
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
    ui_language: Language | None = None

    def for_collection(self, collection_id: int) -> Question:
        return Question(
            question=self.question,
            ui_language=self.ui_language,
            collection_id=collection_id,
            **self.options(),
        )


class Entry(Answer):
    id: int
    conversation_id: int
    request_id: str
    question: str


def permitted_threads(db, collection_id, conversation_id=None):
    """Check dependencies without fetching any message bodies or snapshot text."""
    actor = db.info["actor"]
    member_role = role(db)
    threads = select(Conversation).where(
        Conversation.collection_id == collection_id,
        Conversation.workspace_id == actor.workspace_id,
        Conversation.owner_id == actor.user_id,
    )
    if conversation_id is not None:
        threads = threads.where(Conversation.id == conversation_id)
    ids = threads.with_only_columns(Conversation.id)
    dependencies = db.execute(
        select(Message.conversation_id, Message.source_ids).where(Message.conversation_id.in_(ids))
    ).all()
    # Pre-migration history lacks provenance for uncited context. It remains owner-only.
    allowed = set(
        db.scalars(
            select(Document.id).where(
                Document.collection_id == collection_id, Document.deleted.is_(False), visible(db)
            )
        )
    )
    blocked = {
        tid
        for tid, sources in dependencies
        if (sources is None and member_role != "owner")
        or (sources is not None and not allowed.issuperset(sources))
    }
    return threads.where(Conversation.id.not_in(blocked))


def require_thread(db, collection_id, conversation_id):
    thread = db.scalar(permitted_threads(db, collection_id, conversation_id))
    if thread is None:
        raise HTTPException(404, "Unknown conversation in this collection.")
    return thread


@router.get("", response_model=list[Thread])
def conversations(collection_id: int, db: DB):
    require_collection(db, collection_id)
    return db.scalars(permitted_threads(db, collection_id).order_by(Conversation.id.desc())).all()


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
    result = db.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id)
    ).all()
    require_thread(db, collection_id, conversation_id)
    return result


@router.post("/{conversation_id}/messages", response_model=Entry)
def send(collection_id: int, conversation_id: int, body: Turn, request: Request, db: DB):
    require_thread(db, collection_id, conversation_id)
    result = ask(body.for_collection(collection_id), request, db)
    if not isinstance(result, Answer):
        return result
    message = Message(
        conversation_id=conversation_id,
        question=body.question,
        request_id=str(uuid4()),
        source_ids=request.state.source_ids,
        **result.model_dump(),
    )
    db.add(message)
    db.commit()
    require_thread(db, collection_id, conversation_id)
    return message
