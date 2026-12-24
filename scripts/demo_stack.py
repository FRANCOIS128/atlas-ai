"""Manage only labelled resources belonging to this checkout's local demo."""

import json
import os
import re
import socket
import subprocess
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from atlas.config import Settings
from scripts import local_store

PORTS = {
    "web": ("PORT", 33177),
    "api": ("ATLAS_PORT", 38177),
    "db": ("ATLAS_DB_PORT", 55877),
    "redis": ("ATLAS_REDIS_PORT", 16477),
    "minio": ("ATLAS_MINIO_PORT", 19177),
}
VOLUMES = ("postgres-data", "redis-data", "minio-data")
LABEL = "org.atlas.demo"
REFUSE = "Unrecognized demo resources or checkout. Choose a fresh ATLAS_DEMO_NAME."


def check_port(port):
    with socket.socket() as sock:
        # Docker Desktop leaves recently closed connections in TIME_WAIT.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))


class DemoStack:
    def __init__(self, name):
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,20}", name):
            raise ValueError(
                "Use 2-21 lowercase letters, digits or underscores, starting with a letter."
            )
        offset = os.getenv("ATLAS_DEMO_OFFSET", "0")
        if not re.fullmatch(r"[0-9]{1,4}", offset) or int(offset) > 1000:
            raise ValueError("Set ATLAS_DEMO_OFFSET to 0 through 1000.")
        self.project = "atlas_demo_" + name
        self.marker = Path(".cache") / f"{self.project}.json"
        self.env = {
            key: os.environ[key]
            for key in (
                "PATH",
                "HOME",
                "DOCKER_HOST",
                "DOCKER_CONTEXT",
                "DOCKER_CONFIG",
                "XDG_RUNTIME_DIR",
            )
            if key in os.environ
        }
        self.env.update({key: str(port + int(offset)) for key, port in PORTS.values()})
        self.env.update(
            ATLAS_FORCE_DENSE="true", ATLAS_OLLAMA_PORT=os.getenv("ATLAS_OLLAMA_PORT", "11434")
        )
        values = {
            k: self.env.get("ATLAS_" + k.upper(), f.default)
            for k, f in Settings.model_fields.items()
        }
        self.settings = Settings(_env_file=None, **values)
        self.env["ATLAS_OLLAMA_PORT"] = str(self.settings.ollama_port)
        if self.env["ATLAS_OLLAMA_PORT"] in {self.env[key] for key, _ in PORTS.values()}:
            raise ValueError("Choose ATLAS_DEMO_OFFSET away from the Ollama port.")
        self.url = "http://127.0.0.1:" + self.env["PORT"]

    def _docker(self, *args):
        return subprocess.run(
            ["docker", *args], env=self.env, check=True, text=True, stdout=subprocess.PIPE
        ).stdout.strip()

    def _check(self, starting):
        endpoint = self._docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
        for host in (endpoint, self.env.get("DOCKER_HOST", endpoint)):
            if not host.startswith(
                ("unix://", "npipe://", "tcp://127.0.0.1:", "tcp://localhost:", "tcp://[::1]:")
            ):
                raise RuntimeError("Select a local Docker context.")

        # A minimal Compose override doubles as the ownership record. Never accept extra config.
        fresh = not self.marker.exists()
        if self.marker.is_symlink() or (fresh and not starting):
            raise RuntimeError(REFUSE)
        checkout = sha256(f"{Path.cwd()}:{self.project}".encode()).hexdigest()
        try:
            prior = {} if fresh else json.loads(self.marker.read_text())
            token = uuid4().hex if fresh else prior["x-demo-id"]
        except (ValueError, KeyError, TypeError, OSError):
            raise RuntimeError(REFUSE) from None
        if not isinstance(token, str) or not re.fullmatch("[0-9a-f]{32}", token):
            raise RuntimeError(REFUSE)
        identity = f"{checkout}-{token}"
        labels = {"labels": {LABEL: identity}}
        config = {
            "x-demo-id": token,
            "services": {key: labels for key in (*PORTS, "migrate", "worker")},
            "volumes": {key: labels for key in VOLUMES},
            "networks": {key: labels for key in ("default", "reader")},
        }
        if not fresh and config != prior:
            raise RuntimeError(REFUSE)
        for kind, names in (("volume", VOLUMES), ("network", ("default", "reader"))):
            query = (kind, "ls", "--format", "{{.Name}}", "--filter", f"name={self.project}_")
            expected = {f"{self.project}_{key}" for key in names}
            found = expected.intersection(self._docker(*query).split())
            if found and (
                fresh
                or not found.issubset(
                    self._docker(*query, "--filter", f"label={LABEL}={identity}").split()
                )
            ):
                raise RuntimeError(REFUSE)
        records = self._docker(
            "ps",
            "-a",
            "--filter",
            f"label=com.docker.compose.project={self.project}",
            "--format",
            '{{.Label "org.atlas.demo"}}|{{.Label "com.docker.compose.service"}}|{{.Ports}}',
        )
        owned = {}
        for record in records.splitlines():
            owner, service, ports = record.split("|", 2)
            if owner != identity or service not in config["services"]:
                raise RuntimeError(REFUSE)
            owned[service] = ports
        if starting:
            for service, (key, _) in PORTS.items():
                port = self.env[key]
                if f"127.0.0.1:{port}->" in owned.get(service, ""):
                    continue
                try:
                    check_port(int(port))
                except OSError:
                    raise RuntimeError(
                        f"Demo {service} port busy. Change ATLAS_DEMO_OFFSET."
                    ) from None
            local_store.initialize()
            if fresh:
                with self.marker.open("x") as file:
                    json.dump(config, file)

    def _compose(self, *args):
        self._check(args[0] == "up")
        self._docker(
            "compose",
            "--env-file",
            "/dev/null",
            "-f",
            "compose.yaml",
            "-f",
            str(self.marker),
            "--project-name",
            self.project,
            "--profile",
            "stack",
            *args,
        )

    def start(self):
        self._compose("up", "-d", "--wait", "--build", "--wait-timeout", "240")

    def stop(self):
        self._compose("stop")

    def restart(self):
        self.stop()
        self._compose("up", "-d", "--wait", "--wait-timeout", "240")
