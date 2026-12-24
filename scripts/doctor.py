"""Check local prerequisites without starting or changing services."""

import argparse
import os
import re
import shutil
import socket
import subprocess
import sys

import httpx2 as http
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from fastapi import HTTPException
from pydantic import ValidationError
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry
from sqlalchemy.exc import SQLAlchemyError

from atlas.config import Settings
from atlas.database import engine_for
from atlas.models import Ollama
from evaluation.protocol import frozen


def command(*args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=5, check=True)
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""


def version(output):
    match = re.match(r"^v?(\d+)\.(\d+)\b", output)
    return tuple(map(int, match.groups())) if match else (0, 0)


def host_checks():
    endpoint = command("docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    if not endpoint:
        yield "Install Docker and select a local Docker context."
    elif not endpoint.startswith(
        ("unix://", "npipe://", "tcp://127.0.0.1:", "tcp://[::1]:", "tcp://localhost:")
    ):
        yield "Select a local Docker context before running Compose."
    elif not command("docker", "version", "--format", "{{.Server.Version}}"):
        yield "Start the Docker engine and check docker version."
    if version(command("docker", "compose", "version", "--short")) < (2, 24):
        yield "Install Docker Compose 2.24 or newer."
    if version(command("node", "--version")) < (20, 9) or not command("npm", "--version"):
        print(
            "WARN: Install Node.js >=20.9 and npm for host web commands. Optional for containers.",
            file=sys.stderr,
        )
    try:
        if shutil.disk_usage(".").free < 5 * 1024**3:
            yield "Free at least 5 GiB on the checkout filesystem."
    except OSError:
        yield "Check available disk space on the checkout filesystem."


def port_checks(settings, running):
    web = os.environ.get("PORT", "3000")
    if not re.fullmatch(r"[0-9]{1,5}", web) or not 1 <= int(web) <= 65535:
        yield "Set PORT to a web port from 1 to 65535."
        return
    ports = {"ATLAS_PORT": settings.port, "PORT": int(web)}
    data = {
        "ATLAS_DB_PORT": settings.db_port,
        "ATLAS_MINIO_PORT": settings.minio_port,
        "ATLAS_REDIS_PORT": settings.redis_port,
    }
    seen = {settings.ollama_port: "ATLAS_OLLAMA_PORT"}
    for key, port in (ports | data).items():
        if port in seen:
            yield f"Choose distinct ports for {key} and {seen[port]}."
            continue
        seen[port] = key
        if running and key in data:
            continue
        try:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", port))
        except OSError:
            yield f"Loopback port unavailable. Stop the conflicting service or change {key}."


def model_checks(settings):
    try:
        expected = frozen()["models"]
    except (OSError, KeyError, ValueError, TypeError):
        yield "Restore evaluation/freeze.json and its checksum from the same revision."
        return
    if set(expected) != {settings.embedding_model, settings.chat_model}:
        yield "Use the model tags from evaluation/freeze.json for reproduction."
        return
    try:
        client = Ollama(settings.model_copy(update={"model_timeout": 3}))
        installed = {m["name"]: m["digest"] for m in client.request("tags")["models"]}
    except (HTTPException, KeyError, TypeError):
        yield "Check ATLAS_OLLAMA_PORT and start the local Ollama server with make models."
        return
    for name, digest in expected.items():
        if name not in installed:
            yield f"Missing local model. Run ollama pull {name} on the local server."
        elif installed[name] != digest:
            yield f"Model digest mismatch for {name}. Restore the weights in evaluation/freeze.json."


def service_checks(settings):
    try:
        engine = engine_for(settings)
        try:
            with engine.connect() as connection:
                revisions = MigrationContext.configure(connection).get_current_heads()
                heads = ScriptDirectory.from_config(Config("alembic.ini")).get_heads()
                if set(revisions) != set(heads):
                    yield "Database schema is not at the Alembic head. Run make migrate."
                if not connection.exec_driver_sql(
                    "SELECT 1 FROM pg_extension WHERE extname='vector'"
                ).scalar():
                    yield "Missing pgvector. Check the database image and run make migrate."
        finally:
            engine.dispose()
    except (OSError, SQLAlchemyError, CommandError):
        yield "PostgreSQL check failed. Run make db and verify ATLAS_DB_NAME and ATLAS_DB_PORT."
    try:
        with Redis.from_url(
            settings.broker_url,
            socket_connect_timeout=2,
            socket_timeout=2,
            retry=Retry(NoBackoff(), 0),
        ) as redis:
            if not redis.ping():
                raise RedisError
    except (RedisError, OSError):
        yield "Redis PING failed. Run make db and check ATLAS_REDIS_PORT."
    try:
        with http.Client(timeout=2, trust_env=False) as client:
            client.get(f"http://{settings.minio_endpoint}/minio/health/ready").raise_for_status()
    except http.HTTPError:
        yield "MinIO readiness failed. Run make db and check ATLAS_MINIO_PORT."


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--running",
        action="store_true",
        help="Check live data services after make db and make migrate, before starting API and web.",
    )
    args = parser.parse_args(argv)
    try:
        settings = Settings()
    except ValidationError as exc:
        for error in exc.errors(include_input=False):
            print(
                f"FAIL: Check ATLAS_{error['loc'][0].upper()} in the local settings.",
                file=sys.stderr,
            )
        return 1
    if settings.compose_worker:
        print("FAIL: Unset ATLAS_COMPOSE_WORKER for host checks.", file=sys.stderr)
        return 1
    errors = [*host_checks(), *port_checks(settings, args.running), *model_checks(settings)]
    if args.running:
        errors.extend(service_checks(settings))
    for error in errors:
        print(f"FAIL: {error}", file=sys.stderr)
    if errors:
        return 1
    print(
        "Local prerequisites and data services passed."
        if args.running
        else "Local prerequisites passed."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
