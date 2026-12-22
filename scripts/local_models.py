"""Use an existing local Ollama or start one for the lifetime of a demo."""

import os
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import httpx2 as http

from atlas.config import Settings


def server_command(port: int):
    env = dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{port}", OLLAMA_NO_CLOUD="1")
    local = Path(".cache/bin/ollama")
    if local.is_file():
        binary = str(local.resolve())
        home = Path(".cache/runtime").resolve()
        env.update(HOME=str(home), OLLAMA_MODELS=str(home / "models"))
    else:
        binary = shutil.which("ollama")
    if not binary:
        raise RuntimeError("Install Ollama and pull the two models listed in README.md.")
    return [binary, "serve"], env


@contextmanager
def local_models(settings: Settings):
    url = f"http://127.0.0.1:{settings.ollama_port}/api/tags"
    server = None
    try:
        with http.Client(timeout=45, trust_env=False) as client:
            for _ in range(150):
                try:
                    tags = client.get(url).raise_for_status().json()["models"]
                    break
                except http.ConnectError:
                    if server is None:
                        cmd, env = server_command(settings.ollama_port)
                        server = subprocess.Popen(
                            cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                        )
                    elif server.poll() is not None:
                        raise RuntimeError(
                            "Ollama startup failed. Run make models to diagnose."
                        ) from None
                    time.sleep(0.1)
            else:
                raise RuntimeError("Ollama startup timed out.")
        installed = {t["name"]: t["digest"] for t in tags}
        for name in (settings.embedding_model, settings.chat_model):
            if name not in installed:
                raise RuntimeError(
                    f"Missing local model. Run ollama pull {name} on the local server."
                )
            print(f"{name} @ {installed[name]}")
        yield
    finally:
        if server is not None:
            server.terminate()
            server.wait(timeout=30)


if __name__ == "__main__":
    args, environment = server_command(Settings().ollama_port)
    os.execve(args[0], args, environment)
