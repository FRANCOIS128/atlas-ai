"""Keep interrupted MinIO writes discoverable after a transaction rolls back."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.create_table(
        "pending_originals",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("document_id", sa.Integer, nullable=False),
        sa.Column("fingerprint", sa.String, nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM pending_originals)")):
        raise RuntimeError("Recover pending originals before downgrading.")
    op.drop_table("pending_originals")
