"""Remember retrieval options and fallback outcomes for safe conversation replay."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008"
down_revision = "0007"


def upgrade():
    op.add_column("messages", sa.Column("retrieval", JSONB, nullable=True))


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT FROM messages WHERE retrieval IS NOT NULL)")
    ):
        raise RuntimeError("Cannot drop retrieval history from existing conversations.")
    op.drop_column("messages", "retrieval")
