"""Run browser checks against a temporary API and a production Next.js build."""

import json
import os
import socket
import subprocess
import time
from contextlib import contextmanager, nullcontext

import httpx2 as http

from scripts.demo import api
from scripts.sandbox import credentials, isolated_database


@contextmanager
def workspace(settings=None, *, visual_lab=False):
    database = isolated_database() if settings is None else nullcontext(settings)
    with database as active, api(active, visual_lab=visual_lab) as backend:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        url = f"http://127.0.0.1:{port}"
        env = dict(os.environ, ATLAS_PORT=str(backend.base_url.port), NEXT_TELEMETRY_DISABLED="1")
        server = subprocess.Popen(
            ["node_modules/.bin/next", "start", "-H", "127.0.0.1", "-p", str(port)],
            cwd="web",
            env=env,
        )
        try:
            deadline = time.monotonic() + 30
            with http.Client(base_url=url, timeout=2, trust_env=False) as client:
                while time.monotonic() < deadline:
                    if server.poll() is not None:
                        raise RuntimeError(
                            "Next.js exited during startup. Run the web build first."
                        )
                    try:
                        if client.get("/").is_success:
                            break
                    except http.TransportError:
                        pass
                    time.sleep(0.1)
                else:
                    raise TimeoutError("The local reading workspace did not become ready.")
            yield url, str(backend.base_url).rstrip("/")
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


if __name__ == "__main__":
    with isolated_database() as settings, workspace(settings) as (web_url, api_url):
        for check in ("workspace", "chat", "reader", "layout", "language"):
            subprocess.run(
                ["node", f"checks/{check}.mjs"],
                cwd="web",
                env=dict(os.environ, ATLAS_WEB_URL=web_url, ATLAS_API_URL=api_url),
                input=json.dumps({"credentials": credentials(settings)}),
                text=True,
                check=True,
                timeout=120,
            )
