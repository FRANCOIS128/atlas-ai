"""Record physical PDF pages with no extractable text."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.add_column(
        "document_versions",
        sa.Column("ocr_pages", sa.ARRAY(sa.Integer), nullable=False, server_default="{}"),
    )


def downgrade():
    op.drop_column("document_versions", "ocr_pages")
