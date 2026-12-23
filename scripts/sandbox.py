"""Allocate a fresh database and remove only the database created by this run."""

from contextlib import contextmanager
from uuid import uuid4

from alembic import command
from alembic.config import Config

from atlas.config import Settings
from atlas.database import engine_for
from atlas.storage import ObjectStore


@contextmanager
def isolated_database(revision: str = "head"):
    name = f"atlas_test_{uuid4().hex}"
    admin = engine_for(Settings(db_name="atlas"))
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
        try:
            cfg = Config("alembic.ini")
            cfg.attributes["database_name"] = name
            cfg.attributes["legacy_owner"] = "sandbox-owner"
            command.upgrade(cfg, revision)
            settings = Settings(db_name=name)
            try:
                yield settings
            finally:
                ObjectStore(settings).clear_test_objects()
        finally:
            conn.exec_driver_sql(f'DROP DATABASE "{name}"')
    admin.dispose()
