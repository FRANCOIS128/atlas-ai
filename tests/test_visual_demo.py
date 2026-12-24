"""Verify that interactive mode is intentional and limited to disposable data."""

import secrets
from getpass import GetPassWarning
from types import SimpleNamespace
from warnings import warn

import pytest

from visual import demo, ocr
from visual.lab import router


@pytest.mark.parametrize("flag", ["", "true", "0"])
def test_demo_requires_opt_in_before_preparation(flag, monkeypatch):
    monkeypatch.setenv("ATLAS_VISUAL_LAB", flag)
    with pytest.raises(SystemExit, match="ATLAS_VISUAL_LAB=1"):
        demo.main()


def test_redirected_password_input_rejected(monkeypatch):
    monkeypatch.setenv("ATLAS_VISUAL_LAB", "1")
    monkeypatch.setattr(demo.sys, "stdin", SimpleNamespace(isatty=lambda: False))
    with pytest.raises(SystemExit, match="terminal"):
        demo.main()


def test_refuse_echo_and_short_passwords(monkeypatch):
    def unsafe(prompt):
        warn("Echo", GetPassWarning, stacklevel=2)
        pytest.fail("Must not fall back to echoed input")

    monkeypatch.setattr(demo, "getpass", unsafe)
    with pytest.raises(SystemExit, match="hidden"):
        demo.read_password()
    monkeypatch.setattr(demo, "getpass", lambda prompt: "tiny")
    with pytest.raises(SystemExit, match="12"):
        demo.read_password()


def test_disposable_viewer_access(client, test_settings, monkeypatch, capsys):
    client.app.include_router(router)
    monkeypatch.setattr(
        ocr,
        "recognize",
        lambda *a: [{"text": "Test transcription", "confidence": 1, "y": 0, "height": 0.2}],
    )
    password = secrets.token_urlsafe(24)
    demo.seed(client, test_settings, password)
    assert password not in capsys.readouterr().out
    client.post("/auth/logout").raise_for_status()
    client.post(
        "/auth/login", json={"username": "demo-reader", "password": password}
    ).raise_for_status()
    docs = client.get("/documents").raise_for_status().json()
    assert [d["filename"] for d in docs] == ["guide-a.pdf"]
    assert docs[0]["status"] == "indexed"
    assert client.post("/collections", json={"name": "blocked"}).status_code == 403
