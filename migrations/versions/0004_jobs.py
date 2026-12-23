"""Persist a single recoverable import job for each submitted version."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.create_table(
        "import_jobs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "version_id",
            sa.Integer,
            sa.ForeignKey("document_versions.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("step", sa.String, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("failures", sa.Integer, nullable=False),
        sa.Column("retryable", sa.Boolean, nullable=False),
        sa.Column("error", sa.String),
        sa.CheckConstraint("status IN ('queued','processing','ready','failed')"),
        sa.CheckConstraint("attempts >= 0 AND failures >= 0"),
    )


def downgrade():
    op.drop_table("import_jobs")
