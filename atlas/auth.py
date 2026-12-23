"""Local accounts. The runtime has no registration or bootstrap endpoint."""

import re
import secrets
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from atlas.database import LoginFailure, LoginSession, Membership, User, Workspace, engine_for

router = APIRouter(prefix="/auth")
COOKIE = "atlas_session"
NAME = r"^[a-z0-9][a-z0-9_-]{2,47}$"
LIFETIME = 8 * 3600
hasher = PasswordHasher()


@dataclass(frozen=True)
class Actor:
    user_id: int
    digest: str = field(repr=False)
    workspace_id: int = 1


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    username: str = Field(pattern=NAME)
    password: SecretStr = Field(min_length=1, max_length=256)


def provision(settings, username, password, *, personal_owner=False):
    if not re.fullmatch(NAME, username) or not 12 <= len(password) <= 256:
        raise ValueError("Choose a valid username and a password of 12 to 256 characters.")
    encoded = hasher.hash(password)
    engine = engine_for(settings)
    try:
        with Session(engine) as db, db.begin():
            db.get(Workspace, 1, with_for_update=True)
            user = db.scalar(select(User).where(User.username == username))
            if user is None:
                user = User(username=username)
                db.add(user)
            if user.password_hash is not None:
                raise ValueError("Account already provisioned.")
            user.password_hash = encoded
            db.flush()
            if personal_owner and not db.get(Membership, (1, user.id)):
                if db.scalar(select(Membership).where(Membership.workspace_id == 1)):
                    raise ValueError("Personal library already assigned.")
                db.add(Membership(workspace_id=1, user_id=user.id, role="owner"))
            return user.id
    finally:
        engine.dispose()


def digest(value):
    return sha256(value.encode()).hexdigest()


def csrf(request: Request):
    origin = request.headers.get("origin")
    if (
        request.headers.get("x-atlas-csrf") != "1"
        or (origin is not None and origin != "http://" + request.headers["host"])
        or request.headers.get("sec-fetch-site") not in (None, "same-origin", "none")
    ):
        raise HTTPException(403, "Same-origin request required.")


def session_query(actor):
    return select(LoginSession).where(
        LoginSession.digest == actor.digest,
        LoginSession.user_id == actor.user_id,
        LoginSession.expires_at > func.clock_timestamp(),
    )


def current_session(db, actor):
    return db.scalar(session_query(actor))


def require_session(request: Request):
    value = request.cookies.get(COOKIE, "")
    if not re.fullmatch("[A-Za-z0-9_-]{43}", value):
        raise HTTPException(401, "Sign in required.")
    with Session(request.app.state.engine) as db:
        session = db.get(LoginSession, digest(value))
        if session is None or session.expires_at <= datetime.now(UTC):
            raise HTTPException(401, "Sign in required.")
        actor = Actor(session.user_id, session.digest)
    # A second tab may have replaced the shared cookie since this view loaded.
    expected = request.headers.get("x-atlas-account")
    if expected is not None and expected != str(actor.user_id):
        raise HTTPException(401, "Account changed.")
    if request.method not in {"GET", "HEAD"}:
        csrf(request)
    request.state.actor = actor
    return actor


def library_access(request: Request, actor: Annotated[Actor, Depends(require_session)]):
    value = request.headers.get("x-atlas-workspace", "1")
    if not re.fullmatch("[1-9][0-9]{0,9}", value) or int(value) > 2147483647:
        raise HTTPException(422, "Invalid workspace.")
    request.state.actor = replace(actor, workspace_id=int(value))
    with Session(request.app.state.engine) as db:
        membership = db.get(Membership, (int(value), actor.user_id))
        if not membership or not membership.active:
            raise HTTPException(403, "Workspace access required.")


def identity(user):
    return {"id": user.id, "username": user.username}


@lru_cache(maxsize=1)
def dummy_hash():
    return hasher.hash(secrets.token_urlsafe(32))


@router.post("/login", dependencies=[Depends(csrf)])
def login(body: Credentials, request: Request, response: Response):
    with Session(request.app.state.engine) as db, db.begin():
        # Serialize the small local sign-in path, including failure accounting.
        db.execute(select(func.pg_advisory_xact_lock(7824519)))
        now = datetime.now(UTC)
        db.execute(delete(LoginFailure).where(LoginFailure.failed_at <= now - timedelta(minutes=1)))
        count = select(func.count()).select_from(LoginFailure)
        if (
            db.scalar(count) >= 40
            or db.scalar(count.where(LoginFailure.username == body.username)) >= 5
        ):
            raise HTTPException(429, "Try again in a minute.", headers={"Retry-After": "60"})
        user = db.scalar(select(User).where(User.username == body.username))
        encoded = user.password_hash if user else None
        try:
            verified = hasher.verify(encoded or dummy_hash(), body.password.get_secret_value())
        except VerificationError:
            verified = False
        if not (encoded and verified):
            db.add(LoginFailure(username=body.username, failed_at=now))
            failed = True
        else:
            failed = False
            result = identity(user)
            token = secrets.token_urlsafe(32)
            old = digest(request.cookies.get(COOKIE, ""))
            db.execute(
                delete(LoginSession).where(
                    (LoginSession.digest == old) | (LoginSession.expires_at <= now)
                )
            )
            db.execute(delete(LoginFailure).where(LoginFailure.username == body.username))
            db.add(
                LoginSession(
                    digest=digest(token),
                    user_id=user.id,
                    expires_at=now + timedelta(seconds=LIFETIME),
                )
            )
    if failed:
        raise HTTPException(401, "Invalid credentials.")
    response.set_cookie(COOKIE, token, max_age=LIFETIME, httponly=True, samesite="strict", path="/")
    return result


@router.get("/me")
def me(request: Request, actor: Annotated[Actor, Depends(require_session)]):
    with Session(request.app.state.engine) as db:
        return identity(db.get(User, actor.user_id))


@router.get("/status")
def status(request: Request):
    """Bootstrap a reader without treating an anonymous visit as a login error."""
    try:
        actor = require_session(request)
    except HTTPException as error:
        if error.status_code != 401:
            raise
        return {"user": None}
    return {"user": me(request, actor)}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, actor: Annotated[Actor, Depends(require_session)]):
    with Session(request.app.state.engine) as db, db.begin():
        db.execute(delete(LoginSession).where(LoginSession.digest == actor.digest))
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict")
