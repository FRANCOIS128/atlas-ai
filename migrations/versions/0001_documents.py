"""Store documents, ordered source passages and their embeddings."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0001"
down_revision = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("filename", sa.String, nullable=False),
        sa.Column("fingerprint", sa.String, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("model", sa.String),
        sa.UniqueConstraint("filename", "fingerprint"),
        sa.CheckConstraint("status IN ('pending', 'indexed', 'failed')"),
        sa.CheckConstraint("status != 'indexed' OR model IS NOT NULL"),
    )
    op.create_table(
        "chunks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("document_id", sa.Integer, sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("section", sa.String, nullable=False),
        sa.Column("line_start", sa.Integer, nullable=False),
        sa.Column("line_end", sa.Integer, nullable=False),
        sa.Column("text", sa.String, nullable=False),
        sa.Column("embedding", Vector(1024)),
        sa.UniqueConstraint("document_id", "position"),
        sa.CheckConstraint("position >= 1 AND line_start >= 1 AND line_end >= line_start"),
    )


def downgrade():
    op.drop_table("chunks")
    op.drop_table("documents")
