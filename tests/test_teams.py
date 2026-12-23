"""Local accounts can operate only on the workspaces they administer."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from atlas.auth import provision
from atlas.main import create_app
from scripts.sandbox import authenticated, credentials, isolated_database


@pytest.fixture
def pair():
    with (
        isolated_database() as settings,
        TestClient(create_app(settings)) as first,
        TestClient(create_app(settings)) as second,
    ):
        provision(settings, **credentials(settings, "riley"))
        yield authenticated(first, settings), authenticated(second, settings, "riley")


def assign(client, username="riley", role="viewer"):
    return client.post("/workspaces/1/members", json={"username": username, "role": role})


def test_create_workspace_without_inheriting_other_memberships(pair):
    owner, newcomer = pair
    assert newcomer.get("/workspaces").json() == []
    created = newcomer.post("/workspaces", json={"name": " Field guides "})
    assert created.status_code == 201
    team = created.json()
    assert team["name"] == "Field guides" and team["role"] == "owner"
    assert newcomer.get("/workspaces").json() == [team]
    assert [row["id"] for row in owner.get("/workspaces").json()] == [1]
    assert owner.get(f"/workspaces/{team['id']}/members").status_code == 403
    scope = {"X-Atlas-Workspace": str(team["id"])}
    (library,) = newcomer.get("/collections", headers=scope).json()
    assert library["name"] == "Library" and library["id"] != 1
    assert newcomer.get("/collections").status_code == 403


def test_role_changes_removal_and_readmission(pair):
    owner, other = pair
    members = "/workspaces/1/members"
    initial = owner.get("/workspaces").json()[0]["revision"]
    assert assign(owner, "unknown").status_code == 404
    assert assign(owner, role="admin").status_code == 422
    member = assign(owner).raise_for_status().json()
    assert member["username"] == "riley" and member["role"] == "viewer"
    assert len(owner.get(members).json()) == 2
    assert other.get(members).status_code == 403
    assert assign(other, role="owner").status_code == 403
    assert other.delete(members + "/1").status_code == 403
    assert assign(owner, role="editor").json()["role"] == "editor"
    assert other.get("/workspaces").json()[0]["role"] == "editor"
    assert other.get(members).status_code == 403
    with owner.app.state.engine.begin() as db:
        doc_id = db.exec_driver_sql(
            "INSERT INTO documents(filename,fingerprint,restricted) "
            "VALUES ('manual.txt','temporary',true) RETURNING id"
        ).scalar_one()
        db.exec_driver_sql(
            "INSERT INTO document_grants(workspace_id,user_id,document_id,access) "
            "VALUES (1,%s,%s,'write')",
            (member["user_id"], doc_id),
        )
    route = members + "/" + str(member["user_id"])
    assert owner.delete(route).status_code == 204
    assert other.get("/workspaces").json() == []
    assert owner.delete(route).status_code == 404
    assert assign(owner).json() == member
    assert other.get("/workspaces").json()[0]["revision"] == initial + 4
    with owner.app.state.engine.connect() as db:
        assert db.exec_driver_sql("SELECT count(*) FROM document_grants").scalar_one() == 0


def test_last_owner_cannot_be_removed_or_demoted_even_concurrently(pair):
    first, second = pair
    assert first.delete("/workspaces/1/members/1").status_code == 409
    assert assign(first, "sandbox-owner", "editor").status_code == 409
    assert assign(first, role="owner").status_code == 200
    barrier = Barrier(2)

    def resign(client, username):
        barrier.wait(timeout=5)
        return assign(client, username).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        one = executor.submit(resign, first, "sandbox-owner")
        two = executor.submit(resign, second, "riley")
        assert sorted([one.result(timeout=10), two.result(timeout=10)]) == [200, 409]
    assert sorted(client.get("/workspaces").json()[0]["role"] for client in pair) == [
        "owner",
        "viewer",
    ]
