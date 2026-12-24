"""Exercise the production reader on two separate, authenticated local stacks."""

import json
import os
import secrets
import subprocess
from base64 import b64encode

from atlas.auth import provision
from scripts.sandbox import credentials, isolated_database
from scripts.web_check import workspace
from visual.corpus import files, manifest
from visual.protocol import lock


def probe(enabled):
    with isolated_database() as settings, workspace(settings, visual_lab=enabled) as (url, _):
        viewer = {"username": "sample-viewer", "password": secrets.token_urlsafe(24)}
        provision(settings, **viewer)
        # Only the assertion code sees the box. The app receives PDF bytes and a question.
        payload = {
            "enabled": enabled,
            "owner": credentials(settings),
            "viewer": viewer,
            "pdfs": {name: b64encode(raw).decode() for name, raw in files().items()},
            "target": manifest()["cases"]["A2"],
            "query": lock()["questions"]["A2"][1],
        }
        subprocess.run(
            ["node", "checks/visual.mjs"],
            cwd="web",
            input=json.dumps(payload),
            text=True,
            check=True,
            env=dict(os.environ, ATLAS_WEB_URL=url),
            timeout=420,
        )


if __name__ == "__main__":
    probe(False)
    probe(True)
