"""Progress events and an atomic, replayable final answer. No unverified tokens."""

import json
from uuid import UUID

from anyio.to_thread import run_sync
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from atlas.answers import Question, error_status, generate, validate_answer
from atlas.conversations import Entry, Turn, require_thread
from atlas.database import Message
from atlas.retrieval import DB, Options, selected, verify_active

router = APIRouter(prefix="/collections/{collection_id}/conversations/{conversation_id}")
SUCCESS = {"answered", "empty_library", "insufficient_evidence"}


class Submission(Turn):
    request_id: UUID


def lookup(db, conversation_id, request_id):
    return db.scalar(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.request_id == str(request_id))
        .with_for_update()
    )


def reserve(db, collection_id, conversation_id, body):
    require_thread(db, collection_id, conversation_id)
    # Incomplete work is always safe to reopen, even after a hard server exit.
    created = db.scalar(
        insert(Message)
        .values(
            conversation_id=conversation_id,
            question=body.question,
            request_id=str(body.request_id),
            status="interrupted",
            source_ids=[],
            retrieval={"options": body.options()},
        )
        .on_conflict_do_nothing(index_elements=["conversation_id", "request_id"])
        .returning(Message.id)
    )
    message = lookup(db, conversation_id, body.request_id)
    stored = message.retrieval["options"] if message.retrieval else Options().model_dump()
    if message.question != body.question or stored != body.options():
        raise HTTPException(409, "Request ID already used for another question or scope.")
    result = Entry.model_validate(message, from_attributes=True)
    db.commit()
    return result, created is not None


def search(state, question, actor):
    with Session(state.engine, info={"actor": actor}) as db:
        hits, info = selected(db, state, question)
        return dict(enumerate(hits, 1)), info


def finish(engine, message_id, question, sources, raw, failure, info, actor):
    with Session(engine, info={"actor": actor}) as db, db.begin():
        message = db.get(Message, message_id, with_for_update=True)
        if message.status == "interrupted":
            message.source_ids = sorted({hit.document_id for hit in sources.values()})
            if info is not None:
                message.retrieval = info.model_dump()
            try:
                if failure:
                    message.status = failure
                else:
                    result = validate_answer(db, question, sources, raw)
                    message.status = result.status
                    message.answer = result.answer
                    message.citations = result.model_dump()["citations"]
            except (HTTPException, ValueError) as exc:
                message.status = error_status(exc)
        return Entry.model_validate(message, from_attributes=True)


def check_delivery(state, actor, question, entry, sources=None):
    with Session(state.engine, info={"actor": actor}) as db:
        require_thread(db, question.collection_id, entry.conversation_id)
        if sources:
            verify_active(db, question, sources.values(), lock=False)


async def events(request, entry, created, question):
    seq = 0

    def event(kind, message=None):
        nonlocal seq
        seq += 1
        data = {"type": kind, "message_id": entry.id, "seq": seq}
        if message:
            data["message"] = message.model_dump()
        payload = json.dumps(data, ensure_ascii=False)
        return f"id: {entry.id}:{seq}\nevent: {kind}\ndata: {payload}\n\n"

    if created:
        engine = request.app.state.engine
        models = request.app.state.models
        sources, raw, failure, info = {}, None, None, None
        yield event("retrieval")
        try:
            sources, info = await run_sync(
                search, request.app.state, question, request.state.actor, abandon_on_cancel=True
            )
            if sources:
                if await request.is_disconnected():
                    return
                yield event("generation")
                await run_sync(
                    check_delivery, request.app.state, request.state.actor, question, entry, sources
                )
                raw = await run_sync(generate, question, models, sources, abandon_on_cancel=True)
        except (HTTPException, ValueError) as exc:
            failure = error_status(exc)
        if await request.is_disconnected():
            return
        entry = await run_sync(
            finish, engine, entry.id, question, sources, raw, failure, info, request.state.actor
        )
    # A grant or session can disappear even after a validated answer was saved.
    try:
        await run_sync(check_delivery, request.app.state, request.state.actor, question, entry)
    except HTTPException:
        yield event("revoked")
        return
    kind = "complete" if entry.status in SUCCESS else "error"
    yield event("cancelled" if entry.status == "cancelled" else kind, entry)


@router.post("/stream", response_class=StreamingResponse)
def stream(collection_id: int, conversation_id: int, body: Submission, request: Request, db: DB):
    entry, created = reserve(db, collection_id, conversation_id, body)
    question = Question(question=body.question, collection_id=collection_id, **body.options())
    return StreamingResponse(
        events(request, entry, created, question),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/messages/{request_id}/cancel", response_model=Entry)
def cancel(collection_id: int, conversation_id: int, request_id: UUID, db: DB):
    require_thread(db, collection_id, conversation_id)
    message = lookup(db, conversation_id, request_id)
    if message is None:
        raise HTTPException(404, "Unknown message.")
    if message.status == "interrupted":
        message.status = "cancelled"
    db.commit()
    require_thread(db, collection_id, conversation_id)
    return message
