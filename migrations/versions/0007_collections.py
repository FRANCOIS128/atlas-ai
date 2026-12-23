"""Scope documents to local collections and retain conversation evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007"
down_revision = "0006"


def replace_upload_index(columns):
    op.drop_index("uq_live_upload", table_name="documents")
    op.create_index(
        "uq_live_upload",
        "documents",
        columns,
        unique=True,
        postgresql_where=sa.text("deleted IS FALSE"),
    )


def upgrade():
    op.create_table(
        "collections",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String, nullable=False, unique=True),
    )
    # Allocate the first serial ID for legacy uploads and advance the sequence.
    op.execute("INSERT INTO collections (name) VALUES ('Library')")
    op.add_column(
        "documents",
        sa.Column(
            "collection_id",
            sa.Integer,
            sa.ForeignKey("collections.id"),
            nullable=False,
            server_default="1",
        ),
    )
    replace_upload_index(["collection_id", "filename", "fingerprint"])
    op.create_table(
        "conversations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("collection_id", sa.Integer, sa.ForeignKey("collections.id"), nullable=False),
        sa.Column("title", sa.String, nullable=False),
    )
    op.create_table(
        "messages",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("conversation_id", sa.Integer, sa.ForeignKey("conversations.id"), nullable=False),
        sa.Column("request_id", sa.String, nullable=False),
        sa.Column("question", sa.String, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("answer", sa.String, nullable=False, server_default=""),
        sa.Column("citations", JSONB, nullable=False, server_default="[]"),
        sa.UniqueConstraint("conversation_id", "request_id"),
    )


def downgrade():
    if op.get_bind().scalar(
        sa.text("""
            SELECT EXISTS (SELECT 1 FROM conversations) OR
                   EXISTS (SELECT 1 FROM collections WHERE id <> 1 OR name <> 'Library')
        """)
    ):
        raise RuntimeError("Cannot downgrade without losing collections or conversation history.")
    op.drop_table("messages")
    op.drop_table("conversations")
    replace_upload_index(["filename", "fingerprint"])
    op.drop_column("documents", "collection_id")
    op.drop_table("collections")
