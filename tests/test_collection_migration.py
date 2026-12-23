"""Upgrade a populated Phase 2 library and preserve document identities."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from atlas.database import engine_for
from scripts.sandbox import isolated_database


def test_existing_versions_enter_default_collection_and_deduplicate_only_there():
    with isolated_database("0006") as settings:
        config = Config("alembic.ini")
        config.attributes["database_name"] = settings.db_name
        config.attributes["legacy_owner"] = "steward"
        engine = engine_for(settings)
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql("""
                    INSERT INTO documents (id, filename, fingerprint)
                    VALUES (41, 'guide.md', 'a')
                """)
                conn.exec_driver_sql("""
                    INSERT INTO document_versions
                        (id, document_id, number, filename, fingerprint, processor, status, model)
                    VALUES (73, 41, 1, 'guide.md', 'a', 'md-v1', 'indexed', 'original'),
                           (89, 41, 2, 'guide.md', 'b', 'md-v1', 'indexed', 'original')
                """)
                conn.exec_driver_sql("UPDATE documents SET active_version_id = 89 WHERE id = 41")

            command.upgrade(config, "head")
            command.downgrade(config, "0006")
            command.upgrade(config, "head")
            with engine.begin() as conn:
                rows = conn.exec_driver_sql("""
                    SELECT c.id, c.name, d.id, d.active_version_id, v.id
                    FROM documents d JOIN collections c ON c.id = d.collection_id
                    JOIN document_versions v ON v.document_id = d.id ORDER BY v.number
                """).all()
                assert rows == [(1, "Library", 41, 89, 73), (1, "Library", 41, 89, 89)]
                other = conn.exec_driver_sql(
                    "INSERT INTO collections (name) VALUES ('Second') RETURNING id"
                ).scalar_one()
                assert other > 1
                conn.exec_driver_sql(
                    "INSERT INTO documents (collection_id, filename, fingerprint) "
                    "VALUES (%s, 'guide.md', 'a')",
                    (other,),
                )
                with pytest.raises(IntegrityError), conn.begin_nested():
                    conn.exec_driver_sql(
                        "INSERT INTO documents (filename, fingerprint) VALUES ('guide.md', 'a')"
                    )
        finally:
            engine.dispose()
