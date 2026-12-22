import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from atlas.database import Chunk, Document


def passage(document_id, position=1):
    return Chunk(
        document_id=document_id,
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
        db.add(passage(doc.id))
        db.commit()

    with Session(engine) as db:
        saved, part = db.execute(select(Document, Chunk).join(Chunk)).one()
        assert saved.status == "pending"
        assert part.document_id == saved.id
        assert part.text == "Offline mode lasts two hours."
        assert len(part.embedding) == 1024
        assert part.embedding[0] == 0.5
        doc_id = saved.id
        for bad in (
            passage(doc_id),
            passage(-1),
            Document(filename="sample.md", fingerprint="a" * 64),
        ):
            with pytest.raises(IntegrityError):
                db.add(bad)
                db.commit()
            db.rollback()
        wrong = passage(doc_id, 2)
        wrong.embedding = [0.5] * 12
        with pytest.raises(StatementError, match="1024"):
            db.add(wrong)
            db.commit()
