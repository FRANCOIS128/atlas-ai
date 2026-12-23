"""Verify team access in two real Chromium contexts on a disposable local library."""

import json
import os
import subprocess

import httpx2 as http

from atlas.auth import provision
from scripts.demo import MANUALS, SINGLE
from scripts.local_models import local_models
from scripts.sandbox import authenticated, credentials, isolated_database
from scripts.web_check import workspace


def seed(client, workspace_id, seconds):
    headers = {"X-Atlas-Workspace": str(workspace_id)}
    collection = client.get("/collections", headers=headers).raise_for_status().json()[0]
    body = MANUALS["finch"].replace("20 seconds", f"{seconds} seconds")
    response = client.post(
        "/documents",
        params={"collection_id": collection["id"]},
        headers=headers,
        files={"file": ("Finch.md", body)},
    )
    doc = response.raise_for_status().json()
    if doc["status"] != "indexed":
        raise RuntimeError("Team check needs an indexed manual.")
    return {"workspace": workspace_id, "collection": collection["id"], "document": doc["id"]}


def main():
    with (
        isolated_database() as settings,
        local_models(settings),
        workspace(settings) as (url, api),
        http.Client(
            base_url=api, timeout=settings.model_timeout * 3 + 10, trust_env=False
        ) as client,
    ):
        member = credentials(settings, "team-reader")
        provision(settings, **member)
        authenticated(client, settings)
        second = client.post("/workspaces", json={"name": "Field lab"}).raise_for_status().json()
        inputs = {
            "owner": credentials(settings),
            "member": member,
            "first": seed(client, 1, 20),
            "second": seed(client, second["id"], 47),
            "question": SINGLE,
            "waitMs": max(180, settings.model_timeout * 3) * 1000,
        }
        subprocess.run(
            ["node", "checks/team.mjs"],
            cwd="web",
            env=dict(os.environ, ATLAS_WEB_URL=url),
            input=json.dumps(inputs),
            text=True,
            check=True,
            timeout=max(600, settings.model_timeout * 8),
        )


if __name__ == "__main__":
    main()
