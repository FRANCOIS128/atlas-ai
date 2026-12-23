"""Keep source identities and citations stable across document versions."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.create_table(
        "document_versions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("document_id", sa.Integer, sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("filename", sa.String, nullable=False),
        sa.Column("fingerprint", sa.String, nullable=False),
        sa.Column("processor", sa.String, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("model", sa.String),
        sa.UniqueConstraint("document_id", "id"),
        sa.UniqueConstraint("document_id", "number"),
        sa.UniqueConstraint("document_id", "fingerprint", "processor"),
        sa.CheckConstraint("number >= 1"),
        sa.CheckConstraint("status IN ('pending', 'indexed', 'failed')"),
        sa.CheckConstraint("status != 'indexed' OR model IS NOT NULL"),
    )
    # Let PostgreSQL allocate version IDs, including for sparse legacy document IDs.
    op.execute("""
        INSERT INTO document_versions
            (document_id, number, filename, fingerprint, processor, status, model)
        SELECT id, 1, filename, fingerprint, 'v1', status, model FROM documents
    """)
    op.add_column("documents", sa.Column("active_version_id", sa.Integer))
    op.execute("""
        UPDATE documents d SET active_version_id = v.id
        FROM document_versions v WHERE v.document_id = d.id AND v.status = 'indexed'
    """)
    op.create_foreign_key(
        "fk_documents_active_version",
        "documents",
        "document_versions",
        ["id", "active_version_id"],
        ["document_id", "id"],
    )
    op.drop_column("documents", "status")
    op.drop_column("documents", "model")

    op.add_column("chunks", sa.Column("version_id", sa.Integer))
    op.execute("""
        UPDATE chunks c SET version_id = v.id
        FROM document_versions v WHERE c.document_id = v.document_id
    """)
    op.alter_column("chunks", "version_id", nullable=False)
    op.create_foreign_key(
        "fk_chunks_version",
        "chunks",
        "document_versions",
        ["document_id", "version_id"],
        ["document_id", "id"],
    )
    op.drop_constraint("chunks_document_id_position_key", "chunks")
    op.create_unique_constraint("uq_chunks_version_position", "chunks", ["version_id", "position"])
    op.drop_constraint("chunks_check", "chunks")
    op.alter_column("chunks", "line_start", nullable=True)
    op.alter_column("chunks", "line_end", nullable=True)
    op.add_column("chunks", sa.Column("page", sa.Integer))
    op.add_column("chunks", sa.Column("block", sa.Integer))
    op.create_check_constraint(
        "ck_chunks_locator",
        "chunks",
        "position >= 1 AND num_nonnulls(line_start, page, block) = 1 "
        "AND (line_start IS NULL) = (line_end IS NULL) "
        "AND (line_start IS NULL OR (line_start >= 1 AND line_end >= line_start)) "
        "AND (page IS NULL OR page >= 1) AND (block IS NULL OR block >= 1)",
    )

    op.execute("""
        CREATE FUNCTION reject_source_edit() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Source fields are immutable. Create a new version.'
                USING ERRCODE = '23514';
        END
        $$
    """)
    op.execute("""
        CREATE TRIGGER protect_version BEFORE UPDATE OF
            id, document_id, number, filename, fingerprint, processor
        ON document_versions FOR EACH ROW EXECUTE FUNCTION reject_source_edit()
    """)
    op.execute("""
        CREATE TRIGGER protect_chunk BEFORE UPDATE OF
            id, document_id, version_id, position, section, line_start, line_end, page, block, text
        ON chunks FOR EACH ROW EXECUTE FUNCTION reject_source_edit()
    """)


def downgrade():
    if op.get_bind().scalar(
        sa.text("""
        SELECT EXISTS (SELECT 1 FROM document_versions WHERE number <> 1)
            OR EXISTS (SELECT 1 FROM chunks WHERE line_start IS NULL)
    """)
    ):
        raise RuntimeError("Phase 1 cannot preserve multiple versions or non-line citations.")
    op.execute("DROP TRIGGER protect_chunk ON chunks")
    op.execute("DROP TRIGGER protect_version ON document_versions")
    op.execute("DROP FUNCTION reject_source_edit()")
    op.add_column("documents", sa.Column("status", sa.String))
    op.add_column("documents", sa.Column("model", sa.String))
    op.execute("""
        UPDATE documents d SET status = v.status, model = v.model
        FROM document_versions v WHERE d.id = v.document_id
    """)
    op.alter_column("documents", "status", nullable=False)
    op.create_check_constraint(
        "documents_status_check", "documents", "status IN ('pending', 'indexed', 'failed')"
    )
    op.create_check_constraint(
        "documents_check", "documents", "status != 'indexed' OR model IS NOT NULL"
    )
    op.drop_column("documents", "active_version_id")
    op.drop_constraint("ck_chunks_locator", "chunks")
    op.drop_column("chunks", "page")
    op.drop_column("chunks", "block")
    op.drop_column("chunks", "version_id")
    op.alter_column("chunks", "line_start", nullable=False)
    op.alter_column("chunks", "line_end", nullable=False)
    op.create_unique_constraint(
        "chunks_document_id_position_key", "chunks", ["document_id", "position"]
    )
    op.create_check_constraint(
        "chunks_check", "chunks", "position >= 1 AND line_start >= 1 AND line_end >= line_start"
    )
    op.drop_table("document_versions")
