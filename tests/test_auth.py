"""Local session behavior through the same entry points as the reader."""

import logging
import secrets
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient

from atlas.auth import provision
from atlas.main import create_app

CSRF = {"X-Atlas-CSRF": "1"}
COOKIE = "atlas_session"


@pytest.fixture
def browser(test_settings):
    with TestClient(create_app(test_settings), base_url="http://127.0.0.1:8000") as client:
        yield client


@pytest.fixture
def credentials(test_settings):
    username = "member-" + secrets.token_hex(8)
    password = secrets.token_urlsafe(24)
    provision(test_settings, username, password)
    return {"username": username, "password": password}


def login(browser, credentials):
    response = browser.post("/auth/login", json=credentials, headers=CSRF)
    assert response.status_code == 200
    return response


def assert_private(secret, *outputs):
    if any(secret in output for output in outputs):
        pytest.fail("A credential was included in output", pytrace=False)


def test_anonymous_client_cannot_open_the_library(browser):
    for path in ("/auth/me", "/collections", "/documents", "/imports"):
        assert browser.get(path).status_code == 401
    assert browser.post("/search", json={"query": "Replay"}, headers=CSRF).status_code == 401
    assert browser.get("/health").status_code == 200


def test_login_reload_logout_and_cookie_replay(browser, credentials, caplog):
    caplog.set_level(logging.INFO)
    response = login(browser, credentials)
    flags = {part.strip().lower() for part in response.headers["set-cookie"].split(";")[1:]}
    assert {"httponly", "samesite=strict", "path=/"} <= flags
    identity = response.json()
    assert set(identity) == {"id", "username"} and identity["username"] == credentials["username"]
    token = browser.cookies[COOKIE]
    me = browser.get("/auth/me")
    assert me.json() == identity and "no-store" in me.headers["cache-control"]
    with browser.app.state.engine.connect() as db:
        stored = db.exec_driver_sql(
            "SELECT digest FROM sessions WHERE user_id=%s", (identity["id"],)
        ).scalar_one()
        assert_private(token, stored)
        assert stored == sha256(token.encode()).hexdigest()
    assert browser.post("/auth/logout", headers=CSRF).status_code == 204
    assert COOKIE not in browser.cookies
    browser.cookies.set(COOKIE, token)
    assert browser.get("/auth/me").status_code == 401
    for secret in (credentials["password"], token):
        assert_private(secret, response.text, me.text, caplog.text)


def test_cookie_expires_on_server_and_reauthentication_recovers(browser, credentials):
    identity = login(browser, credentials).json()
    with browser.app.state.engine.begin() as db:
        db.exec_driver_sql(
            "UPDATE sessions SET expires_at=now()-interval '1 minute' WHERE user_id=%s",
            (identity["id"],),
        )
    assert browser.get("/auth/me").status_code == 401
    assert login(browser, credentials).json() == identity
    assert browser.get("/auth/me").json() == identity


def test_unsafe_requests_require_same_origin_and_custom_header(browser, credentials):
    rejected = [
        {},
        {**CSRF, "Origin": "http://127.0.0.1:9000"},
        {**CSRF, "Sec-Fetch-Site": "cross-site"},
    ]
    for headers in rejected:
        assert browser.post("/auth/login", json=credentials, headers=headers).status_code == 403
    assert COOKIE not in browser.cookies
    allowed = {**CSRF, "Origin": "http://127.0.0.1:8000"}
    assert browser.post("/auth/login", json=credentials, headers=allowed).status_code == 200
    for headers in rejected:
        assert browser.post("/auth/logout", headers=headers).status_code == 403
    assert browser.get("/auth/me").status_code == 200


def test_invalid_login_is_redacted_and_throttled(browser, credentials, caplog):
    caplog.set_level(logging.INFO)
    invalid = browser.post("/auth/login", headers=CSRF, json={**credentials, "extra": "x"})
    assert invalid.status_code == 422
    assert_private(credentials["password"], invalid.text, caplog.text)
    wrong = {**credentials, "password": secrets.token_urlsafe(24)}
    for _ in range(5):
        failed = browser.post("/auth/login", json=wrong, headers=CSRF)
        assert failed.status_code == 401
        assert_private(wrong["password"], failed.text, caplog.text)
    limited = browser.post("/auth/login", json=credentials, headers=CSRF)
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) > 0
    assert COOKIE not in browser.cookies


def test_reader_bootstrap_and_stale_tab_cannot_act_as_another_account(browser, credentials):
    assert browser.get("/auth/status").json() == {"user": None}
    user = login(browser, credentials).json()
    assert browser.get("/auth/status").json() == {"user": user}
    wrong = {**CSRF, "X-Atlas-Account": str(user["id"] + 1)}
    assert browser.get("/workspaces", headers=wrong).status_code == 401
    assert browser.post("/workspaces", headers=wrong, json={"name": "Stale"}).status_code == 401
    assert browser.post("/auth/logout", headers=wrong).status_code == 401
    assert browser.get("/workspaces").json() == []
    current = {**CSRF, "X-Atlas-Account": str(user["id"])}
    assert browser.post("/auth/logout", headers=current).status_code == 204
    assert browser.get("/auth/status").json() == {"user": None}
