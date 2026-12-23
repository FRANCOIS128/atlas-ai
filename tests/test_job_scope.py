import pytest
from sqlalchemy.exc import IntegrityError


def test_job_and_version_cannot_cross_workspace(engine):
    with engine.begin() as conn:
        sql = conn.exec_driver_sql
        sql("INSERT INTO workspaces(id, name) VALUES (71, 'Other')")
        sql("INSERT INTO memberships(workspace_id,user_id,role) VALUES (71,1,'viewer')")
        sql("INSERT INTO documents(id, filename, fingerprint) VALUES (37, 'x.md','hash')")
        version = """INSERT INTO document_versions(id,document_id,number,filename,
            fingerprint,processor,status,workspace_id)
            VALUES(6,37,1,'x.md','hash','md-v1','pending',%s)"""
        with pytest.raises(IntegrityError), conn.begin_nested():
            sql(version, (71,))
        sql(version, (1,))
        with pytest.raises(IntegrityError), conn.begin_nested():
            sql("""INSERT INTO import_jobs(version_id,actor_id,workspace_id,status,step,
                attempts,failures,retryable) VALUES (6,1,71,'queued','waiting',0,0,true)""")
        conn.rollback()
