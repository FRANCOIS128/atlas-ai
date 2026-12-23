"""Allow independent re-upload while keeping deleted identities unavailable."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    for name in ("deleted", "cleanup_pending"):
        op.add_column(
            "documents", sa.Column(name, sa.Boolean, nullable=False, server_default="false")
        )
    op.drop_constraint("documents_filename_fingerprint_key", "documents")
    op.create_index(
        "uq_live_upload",
        "documents",
        ["filename", "fingerprint"],
        unique=True,
        postgresql_where=sa.text("deleted IS FALSE"),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM documents WHERE deleted)")):
        raise RuntimeError("Cannot downgrade without losing deletion markers.")
    op.drop_index("uq_live_upload", table_name="documents")
    op.create_unique_constraint(
        "documents_filename_fingerprint_key", "documents", ["filename", "fingerprint"]
    )
    op.drop_column("documents", "deleted")
    op.drop_column("documents", "cleanup_pending")
