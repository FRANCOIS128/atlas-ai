"""Cap restricted document grants at workspace membership."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade():
    op.add_column(
        "workspaces", sa.Column("revision", sa.Integer, nullable=False, server_default="1")
    )
    op.add_column(
        "documents", sa.Column("restricted", sa.Boolean, nullable=False, server_default=sa.false())
    )
    op.create_table(
        "document_grants",
        sa.Column("workspace_id", sa.Integer, nullable=False),
        sa.Column("document_id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, primary_key=True),
        sa.Column("access", sa.String, nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id", "document_id"], ["documents.workspace_id", "documents.id"]
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "user_id"], ["memberships.workspace_id", "memberships.user_id"]
        ),
        sa.CheckConstraint("access IN ('read','write')"),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT FROM documents WHERE restricted)")):
        raise RuntimeError("Refusing to remove active document restrictions")
    op.drop_table("document_grants")
    op.drop_column("documents", "restricted")
    op.drop_column("workspaces", "revision")
