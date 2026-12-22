from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from atlas.config import Settings
from atlas.database import engine_for
from atlas.main import create_app


@pytest.fixture(scope="session")
def test_settings():
    name = f"atlas_test_{uuid4().hex}"
    admin = engine_for(Settings(db_name="atlas"))
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
        try:
            cfg = Config("alembic.ini")
            cfg.attributes["database_name"] = name
            command.upgrade(cfg, "head")
            yield Settings(db_name=name)
        finally:
            conn.exec_driver_sql(f'DROP DATABASE "{name}"')
    admin.dispose()


@pytest.fixture
def engine(test_settings):
    db = engine_for(test_settings)
    with db.begin() as conn:
        conn.exec_driver_sql("TRUNCATE chunks, documents")
    try:
        yield db
    finally:
        db.dispose()


class StubModels:
    def identity(self):
        return "test-model@unit"

    def embed(self, texts):
        return [[1.0] + [0.0] * 1023 for _ in texts]


@pytest.fixture
def client(engine, test_settings):
    with TestClient(create_app(test_settings)) as api:
        api.app.state.models = StubModels()
        yield api
