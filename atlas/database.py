from collections.abc import Iterator
from datetime import datetime

from fastapi import Request
from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    UniqueConstraint,
    create_engine,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from atlas.config import Settings

DIMENSIONS = 1024


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str | None]


class LoginSession(Base):
    __tablename__ = "sessions"
    digest: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginFailure(Base):
    __tablename__ = "login_failures"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str]
    failed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Workspace(Base):
    __tablename__ = "workspaces"
    revision: Mapped[int] = mapped_column(server_default="1")
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (CheckConstraint("role IN ('owner','editor','viewer')"),)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str]
    active: Mapped[bool] = mapped_column(server_default="true")


class Collection(Base):
    __tablename__ = "collections"

    id: Mapped[int] = mapped_column(primary_key=True)
    __table_args__ = (
        UniqueConstraint("workspace_id", "name"),
        UniqueConstraint("workspace_id", "id"),
    )
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), server_default="1")
    name: Mapped[str]


class Conversation(Base):
    __tablename__ = "conversations"
    workspace_id: Mapped[int] = mapped_column(server_default="1")
    owner_id: Mapped[int] = mapped_column(server_default="1")
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "collection_id"], ["collections.workspace_id", "collections.id"]
        ),
        ForeignKeyConstraint(
            ["workspace_id", "owner_id"], ["memberships.workspace_id", "memberships.user_id"]
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id"))
    title: Mapped[str]


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("conversation_id", "request_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"))
    request_id: Mapped[str]
    question: Mapped[str]
    status: Mapped[str]
    answer: Mapped[str] = mapped_column(server_default="")
    retrieval: Mapped[dict | None] = mapped_column(JSONB)
    source_ids: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    citations: Mapped[list[dict]] = mapped_column(JSONB, server_default="[]")


class Document(Base):
    __tablename__ = "documents"
    restricted: Mapped[bool] = mapped_column(server_default="false")
    workspace_id: Mapped[int] = mapped_column(server_default="1")
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "collection_id"], ["collections.workspace_id", "collections.id"]
        ),
        UniqueConstraint("workspace_id", "id"),
        Index(
            "uq_live_upload",
            "collection_id",
            "filename",
            "fingerprint",
            unique=True,
            postgresql_where=text("deleted IS FALSE"),
        ),
        ForeignKeyConstraint(
            ["id", "active_version_id"],
            ["document_versions.document_id", "document_versions.id"],
            name="fk_documents_active_version",
            use_alter=True,
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement="ignore_fk")
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id"), server_default="1")
    filename: Mapped[str]
    fingerprint: Mapped[str]
    active_version_id: Mapped[int | None]
    deleted: Mapped[bool] = mapped_column(server_default="false")
    cleanup_pending: Mapped[bool] = mapped_column(server_default="false")


class DocumentGrant(Base):
    __tablename__ = "document_grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id"], ["documents.workspace_id", "documents.id"]
        ),
        ForeignKeyConstraint(
            ["workspace_id", "user_id"], ["memberships.workspace_id", "memberships.user_id"]
        ),
        CheckConstraint("access IN ('read','write')"),
    )
    workspace_id: Mapped[int]
    document_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(primary_key=True)
    access: Mapped[str]


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    workspace_id: Mapped[int] = mapped_column(server_default="1")
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "document_id"], ["documents.workspace_id", "documents.id"]
        ),
        UniqueConstraint("workspace_id", "id"),
        UniqueConstraint("document_id", "id"),
        UniqueConstraint("document_id", "number"),
        UniqueConstraint("document_id", "fingerprint", "processor"),
        CheckConstraint("number >= 1"),
        CheckConstraint("status IN ('pending', 'indexed', 'failed')"),
        CheckConstraint("status != 'indexed' OR model IS NOT NULL"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    number: Mapped[int]
    filename: Mapped[str]
    fingerprint: Mapped[str]
    ocr_pages: Mapped[list[int]] = mapped_column(ARRAY(Integer), server_default="{}")
    processor: Mapped[str] = mapped_column(default="v1")
    status: Mapped[str] = mapped_column(default="pending")
    model: Mapped[str | None]


class PendingOriginal(Base):
    # No foreign keys: the upload and even its parent document can roll back.
    __tablename__ = "pending_originals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    document_id: Mapped[int]
    fingerprint: Mapped[str]


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("version_id", "position"),
        ForeignKeyConstraint(
            ["document_id", "version_id"],
            ["document_versions.document_id", "document_versions.id"],
            name="fk_chunks_version",
        ),
        CheckConstraint(
            "position >= 1 AND num_nonnulls(line_start, page, block) = 1 "
            "AND (line_start IS NULL) = (line_end IS NULL) "
            "AND (line_start IS NULL OR (line_start >= 1 AND line_end >= line_start)) "
            "AND (page IS NULL OR page >= 1) AND (block IS NULL OR block >= 1)",
            name="ck_chunks_locator",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    version_id: Mapped[int]
    position: Mapped[int]
    section: Mapped[str]
    line_start: Mapped[int | None]
    line_end: Mapped[int | None]
    page: Mapped[int | None]
    block: Mapped[int | None]
    text: Mapped[str]
    embedding: Mapped[list[float] | None] = mapped_column(Vector(DIMENSIONS))


class ImportJob(Base):
    __tablename__ = "import_jobs"
    workspace_id: Mapped[int] = mapped_column(server_default="1")
    actor_id: Mapped[int] = mapped_column(server_default="1")
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "version_id"],
            ["document_versions.workspace_id", "document_versions.id"],
        ),
        ForeignKeyConstraint(
            ["workspace_id", "actor_id"], ["memberships.workspace_id", "memberships.user_id"]
        ),
        CheckConstraint("status IN ('queued','processing','ready','failed')"),
        CheckConstraint("attempts >= 0 AND failures >= 0"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"), unique=True)
    status: Mapped[str] = mapped_column(default="queued")
    step: Mapped[str] = mapped_column(default="waiting")
    attempts: Mapped[int] = mapped_column(default=0)
    failures: Mapped[int] = mapped_column(default=0)
    retryable: Mapped[bool] = mapped_column(default=True)
    error: Mapped[str | None]


def engine_for(settings: Settings):
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )


def session_for(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        session.info["actor"] = request.state.actor
        yield session
