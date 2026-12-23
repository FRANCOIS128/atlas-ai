import secrets

import pytest
from fastapi.testclient import TestClient

from atlas.auth import provision
from atlas.main import create_app
from scripts.sandbox import isolated_database


def test_new_account_cannot_take_over_a_personal_library():
    with isolated_database() as settings, TestClient(create_app(settings)) as client:
        password = secrets.token_urlsafe(24)
        provision(settings, "newcomer", password)
        with pytest.raises(ValueError):
            provision(settings, "newcomer", secrets.token_urlsafe(24))
        with pytest.raises(ValueError):
            provision(settings, "intruder", secrets.token_urlsafe(24), personal_owner=True)
        client.headers["X-Atlas-CSRF"] = "1"
        status = client.post(
            "/auth/login", json={"username": "newcomer", "password": password}
        ).status_code
        assert status == 200
        assert client.get("/auth/me").json()["username"] == "newcomer"
        assert client.get("/collections").status_code == 403
        assert client.post("/ask", json={"question": "scope?"}).status_code == 403
