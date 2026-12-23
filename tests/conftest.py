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
            "TRUNCATE document_grants, sessions, login_failures, pending_originals, import_jobs, chunks, document_versions, documents, "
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


@pytest.fixture
def team():
    from contextlib import ExitStack
    from types import SimpleNamespace

    from atlas.auth import provision
    from scripts.sandbox import credentials

    with ExitStack() as stack:
        settings = stack.enter_context(isolated_database())

        def member(name):
            client = stack.enter_context(TestClient(create_app(settings)))
            client.app.state.models = StubModels()
            if name != "sandbox-owner":
                provision(settings, **credentials(settings, name))
            return authenticated(client, settings, name)

        owner = member("sandbox-owner")
        editor = member("writer")
        viewer = member("reader")

        def assign(workspace, username, role):
            return (
                owner.post(
                    f"/workspaces/{workspace}/members", json={"username": username, "role": role}
                )
                .raise_for_status()
                .json()
            )

        writer_id = editor.get("/auth/me").json()["id"]
        reader_id = viewer.get("/auth/me").json()["id"]
        assign(1, "writer", "editor")
        assign(1, "reader", "viewer")
        other = owner.post("/workspaces", json={"name": "Second"}).raise_for_status().json()["id"]
        assign(other, "writer", "viewer")
        header = {"X-Atlas-Workspace": str(other)}
        other_collection = (
            owner.get("/collections", headers=header).raise_for_status().json()[0]["id"]
        )
        yield SimpleNamespace(
            owner=owner,
            editor=editor,
            viewer=viewer,
            assign=assign,
            writer_id=writer_id,
            reader_id=reader_id,
            other=other,
            header=header,
            other_collection=other_collection,
            settings=settings,
        )
