import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from atlas.database import Chunk, Document, DocumentVersion


def passage(document_id, version_id, position=1):
    return Chunk(
        document_id=document_id,
        version_id=version_id,
        position=position,
        section="Limits",
        line_start=3,
        line_end=4,
        text="Offline mode lasts two hours.",
        embedding=[0.5] * 1024,
    )


def test_migration_and_round_trip(client, engine):
    assert client.get("/ready").json() == {"status": "ready"}
    with Session(engine) as db:
        doc = Document(filename="sample.md", fingerprint="a" * 64)
        db.add(doc)
        db.flush()
        version = DocumentVersion(
            document_id=doc.id, number=1, filename=doc.filename, fingerprint=doc.fingerprint
        )
        db.add(version)
        db.flush()
        db.add(passage(doc.id, version.id))
        db.commit()

    with Session(engine) as db:
        saved, part = db.execute(select(Document, Chunk).join(Chunk)).one()
        version = db.get(DocumentVersion, part.version_id)
        assert version.status == "pending" and version.processor == "v1"
        assert version.document_id == saved.id
        assert part.document_id == saved.id
        assert part.text == "Offline mode lasts two hours."
        assert len(part.embedding) == 1024
        assert part.embedding[0] == 0.5
        doc_id, version_id = saved.id, version.id
        for bad in (
            passage(doc_id, version_id),
            passage(-1, version_id),
            passage(doc_id, -1),
            DocumentVersion(
                document_id=doc_id, number=2, filename="other.md", fingerprint="a" * 64
            ),
            Document(filename="sample.md", fingerprint="a" * 64),
        ):
            with pytest.raises(IntegrityError):
                db.add(bad)
                db.commit()
            db.rollback()
        wrong = passage(doc_id, version_id, 2)
        wrong.embedding = [0.5] * 12
        with pytest.raises(StatementError, match="1024"):
            db.add(wrong)
            db.commit()


def test_upgrade_keeps_legacy_ids_sources_and_embeddings():
    from alembic import command
    from alembic.config import Config

    from atlas.database import engine_for
    from scripts.sandbox import isolated_database

    with isolated_database("0001") as settings:
        legacy = engine_for(settings)
        try:
            with legacy.begin() as conn:
                conn.exec_driver_sql("""
                    INSERT INTO documents (id, filename, fingerprint, status, model)
                    VALUES (41, 'guide.md', 'abc', 'indexed', 'current'),
                           (93, 'pending.md', 'def', 'pending', NULL),
                           (99, 'error.md', 'ghi', 'failed', NULL)
                """)
                conn.exec_driver_sql("""
                    INSERT INTO chunks (id, document_id, position, section, line_start,
                                        line_end, text, embedding)
                    VALUES (73, 41, 1, 'Setup', 4, 5, 'Offline mode.',
                            array_fill(0.25::real, ARRAY[1024])::vector)
                """)
            config = Config("alembic.ini")
            config.attributes["database_name"] = settings.db_name
            config.attributes["legacy_owner"] = "steward"
            command.upgrade(config, "head")
            with legacy.begin() as conn:
                rows = conn.exec_driver_sql("""
                    SELECT d.id, v.number, v.filename, v.fingerprint, v.status, v.model,
                           d.active_version_id = v.id
                    FROM documents d JOIN document_versions v ON v.document_id = d.id
                    ORDER BY d.id
                """).all()
                assert rows == [
                    (41, 1, "guide.md", "abc", "indexed", "current", True),
                    (93, 1, "pending.md", "def", "pending", None, None),
                    (99, 1, "error.md", "ghi", "failed", None, None),
                ]
                chunk = conn.exec_driver_sql("""
                    SELECT c.id, c.document_id, c.position, c.section, c.line_start, c.line_end,
                           c.text, vector_dims(c.embedding), (c.embedding::real[])[1]
                    FROM chunks c JOIN documents d ON d.active_version_id = c.version_id
                """).one()
                assert chunk == (73, 41, 1, "Setup", 4, 5, "Offline mode.", 1024, 0.25)
        finally:
            legacy.dispose()


def test_source_identity_and_locator_constraints(engine):
    with Session(engine) as db:
        first = Document(filename="a.md", fingerprint="one")
        second = Document(filename="b.md", fingerprint="two")
        db.add_all([first, second])
        db.flush()
        version = DocumentVersion(
            document_id=first.id, number=1, filename="a.md", fingerprint="one"
        )
        db.add(version)
        db.flush()
        part = passage(first.id, version.id)
        db.add(part)
        db.commit()
        for record, name, value in [
            (version, "filename", "other.md"),
            (part, "text", "Replacement text"),
            (part, "line_start", 1),
            (second, "active_version_id", version.id),
        ]:
            with pytest.raises(IntegrityError):
                setattr(record, name, value)
                db.commit()
            db.rollback()
        for start, end, page, block in [
            (None, None, None, None),
            (1, None, None, None),
            (1, 1, 1, None),
            (None, None, 2, 1),
            (None, None, 0, None),
        ]:
            bad = passage(first.id, version.id, 2)
            bad.line_start, bad.line_end, bad.page, bad.block = start, end, page, block
            db.add(bad)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
        db.add(passage(second.id, version.id, 2))
        with pytest.raises(IntegrityError):
            db.commit()
