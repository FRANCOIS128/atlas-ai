"""Opt in to a disposable, local reader containing one original scanned guide."""

import os
import sys
import warnings
from getpass import GetPassWarning, getpass

from fastapi.testclient import TestClient

from atlas.auth import provision
from scripts.sandbox import authenticated, isolated_database
from scripts.web_check import workspace
from visual.corpus import files
from visual.lab import create_lab
from visual.protocol import lock

VIEWER = "demo-reader"


def read_password():
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            password = getpass("Demo reader password: ")
        except GetPassWarning:
            raise SystemExit("A terminal with hidden input is required.") from None
    if not 12 <= len(password) <= 256:
        raise SystemExit("Use a temporary password of 12 to 256 characters.")
    return password


def seed(client, settings, password):
    if settings != client.app.state.settings or not settings.db_name.startswith("atlas_test_"):
        raise ValueError("Use an isolated demo database.")
    name = "guide-a.pdf"
    data = (
        client.post("/visual/import", files={"file": (name, files()[name], "application/pdf")})
        .raise_for_status()
        .json()
    )
    if data["status"] != "indexed" or 1 in data["ocr_pages"]:
        raise RuntimeError("No reliable OCR on page 1. Check the local Vision engine.")
    provision(settings, VIEWER, password)
    client.post(
        "/workspaces/1/members", json={"username": VIEWER, "role": "viewer"}
    ).raise_for_status()


def main():
    if os.environ.get("ATLAS_VISUAL_LAB") != "1":
        raise SystemExit("Set ATLAS_VISUAL_LAB=1 to start the disposable visual lab.")
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal for the demo.")
    print("Choose a temporary password of 12 to 256 characters.", flush=True)
    password = read_password()
    with isolated_database() as settings:
        with TestClient(create_lab(settings)) as client:
            seed(authenticated(client, settings), settings, password)
        del password
        with workspace(settings, visual_lab=True) as (url, _):
            print(f"Open {url} and sign in as {VIEWER}.")
            print(lock()["questions"]["A2"][1])
            print("Click the citation to inspect the highlighted sentence on page 1.")
            input("Press Enter to stop the disposable demo: ")


if __name__ == "__main__":
    main()
