from collections.abc import Iterator

from fastapi import Request
from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from atlas.config import Settings

DIMENSIONS = 1024


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("filename", "fingerprint"),
        CheckConstraint("status IN ('pending', 'indexed', 'failed')"),
        CheckConstraint("status != 'indexed' OR model IS NOT NULL"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str]
    fingerprint: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")
    model: Mapped[str | None]


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "position"),
        CheckConstraint("position >= 1 AND line_start >= 1 AND line_end >= line_start"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    position: Mapped[int]
    section: Mapped[str]
    line_start: Mapped[int]
    line_end: Mapped[int]
    text: Mapped[str]
    embedding: Mapped[list[float] | None] = mapped_column(Vector(DIMENSIONS))


def engine_for(settings: Settings):
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )


def session_for(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session
