"""Verify ownership changes against isolated Phase 4 snapshots."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from atlas.database import engine_for
from scripts.sandbox import isolated_database


@pytest.fixture
def snapshot():
    with isolated_database("0008") as settings:
        cfg = Config("alembic.ini")
        cfg.attributes["database_name"] = settings.db_name
        engine = engine_for(settings)
        try:
            yield cfg, engine
        finally:
            engine.dispose()


def test_empty_library_does_not_assign_the_first_account(snapshot):
    cfg, engine = snapshot
    command.upgrade(cfg, "head")
    with engine.begin() as db:
        assert db.exec_driver_sql("SELECT workspace_id,name FROM collections").all() == [
            (1, "Library")
        ]
        assert db.exec_driver_sql("SELECT COUNT(*) FROM users").scalar_one() == 0
        db.exec_driver_sql("INSERT INTO users(username) VALUES ('visitor')")
        assert db.exec_driver_sql("SELECT COUNT(*) FROM memberships").scalar_one() == 0


def test_legacy_owner_is_required_and_keeps_all_evidence(snapshot):
    cfg, engine = snapshot
    with engine.begin() as db:
        db.exec_driver_sql("INSERT INTO collections(id,name) VALUES (7,'Guides')")
        db.exec_driver_sql("""
            INSERT INTO documents(id,collection_id,filename,fingerprint)
            VALUES (19,7,'guide.txt','abc')
        """)
        db.exec_driver_sql("""
            INSERT INTO document_versions(id,document_id,number,filename,fingerprint,
                                          processor,status,model)
            VALUES (31,19,1,'guide.txt','abc','txt-v1','indexed','old-model')
        """)
        db.exec_driver_sql("UPDATE documents SET active_version_id=31 WHERE id=19")
        db.exec_driver_sql("""
            INSERT INTO chunks(id,document_id,version_id,position,section,line_start,line_end,text)
            VALUES (45,19,31,1,'Limits',1,1,'Seven minutes.')
        """)
        db.exec_driver_sql("""
            INSERT INTO import_jobs(id,version_id,status,step,attempts,failures,retryable)
            VALUES (61,31,'ready','done',1,0,false)
        """)
        db.exec_driver_sql("""
            INSERT INTO conversations(id,collection_id,title) VALUES (72,7,'Test')
        """)
        db.exec_driver_sql("""
            INSERT INTO messages(id,conversation_id,request_id,question,status,answer,citations)
            VALUES (84,72,'request','Duration?','answered','Seven minutes.','[{"chunk_id":45}]')
        """)
    with pytest.raises(RuntimeError, match="legacy_owner"):
        command.upgrade(cfg, "head")
    with engine.connect() as db:
        assert db.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == "0008"
        assert db.exec_driver_sql("SELECT answer FROM messages").scalar_one() == "Seven minutes."
    cfg.attributes["legacy_owner"] = "steward"
    command.upgrade(cfg, "head")
    with engine.begin() as db:
        assert db.exec_driver_sql("""
            SELECT u.username,u.password_hash IS NULL,m.role,m.active,c.id,d.id,v.id,k.id,
                   k.text,j.id,j.status,t.id,a.id,a.answer,a.citations
            FROM users u JOIN memberships m ON m.user_id=u.id
            JOIN collections c ON c.workspace_id=m.workspace_id
            JOIN documents d ON d.collection_id=c.id AND d.workspace_id=m.workspace_id
            JOIN document_versions v ON d.active_version_id=v.id AND v.workspace_id=m.workspace_id
            JOIN chunks k ON k.version_id=v.id
            JOIN import_jobs j ON j.version_id=v.id AND j.actor_id=u.id
            JOIN conversations t ON t.collection_id=c.id AND t.owner_id=u.id
            JOIN messages a ON a.conversation_id=t.id
        """).one() == (
            "steward",
            True,
            "owner",
            True,
            7,
            19,
            31,
            45,
            "Seven minutes.",
            61,
            "ready",
            72,
            84,
            "Seven minutes.",
            [{"chunk_id": 45}],
        )
        db.exec_driver_sql("INSERT INTO workspaces(id,name) VALUES (3,'Other')")
        db.exec_driver_sql("INSERT INTO collections(workspace_id,name) VALUES (3,'Guides')")
        db.exec_driver_sql(
            "INSERT INTO memberships(workspace_id,user_id,role) VALUES (3,1,'owner')"
        )
        for table in ("conversations", "documents", "import_jobs"):
            with pytest.raises(IntegrityError), db.begin_nested():
                db.exec_driver_sql(f"UPDATE {table} SET workspace_id=3")
