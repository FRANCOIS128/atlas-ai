"""Bind existing resources to a named local owner on explicit instruction only."""

import re

import sqlalchemy as sa
from alembic import context, op

revision = "0009"
down_revision = "0008"

PARENTS = (
    ("documents", "collections", "collection_id", None),
    ("document_versions", "documents", "document_id", None),
    ("conversations", "collections", "collection_id", "owner_id"),
    ("import_jobs", "document_versions", "version_id", "actor_id"),
)


def attach(table, name):
    op.add_column(table, sa.Column(name, sa.Integer, server_default="1", nullable=False))


def upgrade():
    db = op.get_bind()
    owner = context.config.attributes.get("legacy_owner") or context.get_x_argument(
        as_dictionary=True
    ).get("legacy_owner")
    db.execute(
        sa.text("LOCK TABLE collections, documents, conversations IN SHARE ROW EXCLUSIVE MODE")
    )
    populated = db.scalar(
        sa.text("""
        SELECT EXISTS(SELECT FROM documents) OR EXISTS(SELECT FROM conversations)
        OR EXISTS(SELECT FROM collections WHERE id <> 1 OR name <> 'Library')
    """)
    )
    if (populated or owner is not None) and not re.fullmatch(
        "[a-z0-9][a-z0-9_-]{2,47}", owner or ""
    ):
        raise RuntimeError(
            "Specify the local legacy_owner explicitly with alembic -x legacy_owner=NAME upgrade head"
        )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String, unique=True, nullable=False),
        sa.Column("password_hash", sa.String),
    )
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String, nullable=False),
    )
    op.create_table(
        "memberships",
        sa.Column("workspace_id", sa.Integer, sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("role", sa.String, nullable=False),
        sa.Column("active", sa.Boolean, server_default=sa.true(), nullable=False),
        sa.CheckConstraint("role IN ('owner','editor','viewer')"),
    )
    op.execute("INSERT INTO workspaces(name) VALUES ('Personal')")
    if owner:
        db.execute(sa.text("INSERT INTO users(username) VALUES (:name)"), {"name": owner})
        op.execute("INSERT INTO memberships(workspace_id,user_id,role) VALUES (1,1,'owner')")
    op.drop_constraint("collections_name_key", "collections")
    attach("collections", "workspace_id")
    op.create_foreign_key(
        "fk_collection_workspace", "collections", "workspaces", ["workspace_id"], ["id"]
    )
    op.create_unique_constraint("uq_collection_name", "collections", ["workspace_id", "name"])
    op.create_unique_constraint("uq_collection_workspace", "collections", ["workspace_id", "id"])
    for table, parent, column, actor in PARENTS:
        attach(table, "workspace_id")
        op.create_foreign_key(
            "fk_workspace_" + table, table, parent, ["workspace_id", column], ["workspace_id", "id"]
        )
        if actor:
            attach(table, actor)
            op.create_foreign_key(
                "fk_member_" + table,
                table,
                "memberships",
                ["workspace_id", actor],
                ["workspace_id", "user_id"],
            )
        else:
            op.create_unique_constraint("uq_workspace_" + table, table, ["workspace_id", "id"])


def downgrade():
    if op.get_bind().scalar(
        sa.text("""
      SELECT EXISTS(SELECT FROM workspaces WHERE id<>1 OR name<>'Personal')
        OR EXISTS(SELECT FROM users WHERE id<>1 OR password_hash IS NOT NULL)
        OR EXISTS(SELECT FROM memberships WHERE role<>'owner' OR NOT active)
        OR EXISTS(SELECT FROM conversations) OR EXISTS(SELECT FROM import_jobs)
    """)
    ):
        raise RuntimeError("Refusing to discard team data")
    for table, _, _, actor in reversed(PARENTS):
        if actor:
            op.drop_column(table, actor)
        op.drop_column(table, "workspace_id")
    op.drop_column("collections", "workspace_id")
    op.create_unique_constraint("collections_name_key", "collections", ["name"])
    for table in ("memberships", "workspaces", "users"):
        op.drop_table(table)
