"""Track all model context documents, including those omitted from the answer."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade():
    op.add_column("messages", sa.Column("source_ids", sa.ARRAY(sa.Integer), nullable=True))


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS(SELECT FROM messages WHERE source_ids IS NOT NULL)")
    ):
        raise RuntimeError("Refusing to discard message evidence dependencies")
    op.drop_column("messages", "source_ids")
