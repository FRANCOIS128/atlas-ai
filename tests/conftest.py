import pytest
from fastapi.testclient import TestClient

from atlas.database import engine_for
from atlas.main import create_app
from scripts.sandbox import authenticated, isolated_database


@pytest.fixture(scope="session")
def test_settings():
    with isolated_database() as settings:
        yield settings


@pytest.fixture
def engine(test_settings):
    db = engine_for(test_settings)
    with db.begin() as conn:
        conn.exec_driver_sql(
            "TRUNCATE sessions, login_failures, pending_originals, import_jobs, chunks, document_versions, documents, "
            "messages, conversations, collections"
        )
        conn.exec_driver_sql("INSERT INTO collections (id, name) VALUES (1, 'Library')")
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
        authenticated(api, test_settings)
        api.app.state.models = StubModels()
        yield api
