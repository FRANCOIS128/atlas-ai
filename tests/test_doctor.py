import socket
import subprocess
import sys
from contextlib import ExitStack
from types import SimpleNamespace

import httpx2 as http
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from redis import Redis
from sqlalchemy import create_engine

from evaluation.protocol import frozen
from scripts import doctor


def test_help_distinguishes_running_services():
    result = subprocess.run(
        [sys.executable, "-m", "scripts.doctor", "--help"],
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--running" in result.stdout and "make migrate" in " ".join(result.stdout.split())


@pytest.fixture
def host(monkeypatch):
    monkeypatch.setenv("ATLAS_COMPOSE_WORKER", "false")
    monkeypatch.setenv("ATLAS_EMBEDDING_MODEL", "qwen3-embedding:0.6b")
    ports = {}
    with ExitStack() as stack:
        for key in (
            "ATLAS_DB_PORT",
            "ATLAS_REDIS_PORT",
            "ATLAS_MINIO_PORT",
            "ATLAS_OLLAMA_PORT",
            "ATLAS_PORT",
            "PORT",
        ):
            sock = stack.enter_context(socket.socket())
            sock.bind(("127.0.0.1", 0))
            ports[key] = sock.getsockname()[1]
            monkeypatch.setenv(key, str(ports[key]))
    commands = {
        "docker context inspect": "unix:///var/run/docker.sock",
        "docker version": "29.0.0",
        "docker compose version": "v2.24.0-desktop.1",
        "node": "v20.9.0",
        "npm": "10.0.0",
    }

    def run(args, **kwargs):
        output = commands[" ".join(args).split(" --", 1)[0]]
        if output is None:
            raise FileNotFoundError("private details")
        return subprocess.CompletedProcess(args, 0, output, "")

    def get(client, url):
        if url == "tags":
            assert str(client.base_url) == f"http://127.0.0.1:{ports['ATLAS_OLLAMA_PORT']}/api/"
            return http.Response(
                200, json={"models": state.models}, request=http.Request("GET", client.base_url)
            )
        assert url == f"http://127.0.0.1:{ports['ATLAS_MINIO_PORT']}/minio/health/ready"
        return http.Response(state.status, request=http.Request("GET", url))

    state = SimpleNamespace(
        ports=ports,
        commands=commands,
        status=200,
        free=10 * 1024**3,
        models=[{"name": name, "digest": digest} for name, digest in frozen()["models"].items()],
    )
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(http.Client, "get", get)
    monkeypatch.setattr("shutil.disk_usage", lambda path: state)
    return state


@pytest.mark.parametrize("tool", ["node", "npm"])
def test_host_web_tools_are_optional_for_containers(host, tool, capsys):
    host.commands[tool] = None
    assert doctor.main([]) == 0
    assert "warn" in capsys.readouterr().err.lower()


def test_independent_failures_are_reported_without_raw_output(host, capsys):
    host.commands.update({"docker version": None, "docker compose version": "2.23.9"})
    host.free = 1024
    host.models = [{"name": "qwen3:4b-instruct", "digest": "private details"}]
    assert doctor.main([]) == 1
    errors = capsys.readouterr().err
    for hint in ("Docker engine", "Compose", "GiB", "ollama pull qwen3-embedding:0.6b", "digest"):
        assert hint in errors
    assert "private details" not in errors


@pytest.mark.parametrize(
    "name", ["ATLAS_DB_PORT", "ATLAS_MINIO_PORT", "ATLAS_REDIS_PORT", "ATLAS_PORT", "PORT"]
)
def test_preflight_detects_a_real_conflict_on_an_overridden_port(host, name, capsys):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", host.ports[name]))
        listener.listen()
        assert doctor.main([]) == 1
    assert name in capsys.readouterr().err


def test_duplicate_or_invalid_ports_fail_safely(host, monkeypatch, capsys):
    monkeypatch.setenv("PORT", str(host.ports["ATLAS_PORT"]))
    assert doctor.main([]) == 1
    assert "ATLAS_PORT" in capsys.readouterr().err
    monkeypatch.setenv("PORT", "private details")
    assert doctor.main([]) == 1
    errors = capsys.readouterr().err
    assert "PORT" in errors and "private details" not in errors


@pytest.mark.parametrize("revision", [None, "0001", "head"])
def test_running_checks_database_revision_and_liveness(host, monkeypatch, capsys, revision):
    db = create_engine("sqlite://")
    with db.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE pg_extension (extname TEXT)")
        connection.exec_driver_sql("INSERT INTO pg_extension VALUES ('vector')")
        if revision:
            head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
            connection.exec_driver_sql("CREATE TABLE alembic_version (version_num TEXT)")
            connection.exec_driver_sql(
                "INSERT INTO alembic_version VALUES (?)",
                (head if revision == "head" else revision,),
            )
    monkeypatch.setattr(doctor, "engine_for", lambda settings: db)
    monkeypatch.setattr(Redis, "ping", lambda self: True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", host.ports["ATLAS_DB_PORT"]))
        assert doctor.main(["--running"]) == (0 if revision == "head" else 1)
    if revision != "head":
        assert "make migrate" in capsys.readouterr().err


def test_running_reports_unavailable_services_together(host, monkeypatch, capsys):
    def offline(*args):
        raise ConnectionError("private details")

    monkeypatch.setattr(doctor, "engine_for", offline)
    monkeypatch.setattr(Redis, "ping", offline)
    host.status = 503
    assert doctor.main(["--running"]) == 1
    errors = capsys.readouterr().err
    assert "PostgreSQL" in errors and "MinIO" in errors and "Redis" in errors
    assert "private details" not in errors


def test_remote_docker_context_is_rejected(host, capsys):
    host.commands["docker context inspect"] = "ssh://some-host"
    del host.commands["docker version"]
    assert doctor.main([]) == 1
    errors = capsys.readouterr().err
    assert "local Docker" in errors and "some-host" not in errors


def test_ollama_outage_suggests_local_server_without_raw_error(host, monkeypatch, capsys):
    def offline(*args):
        raise http.ConnectError("private details")

    monkeypatch.setattr(http.Client, "get", offline)
    assert doctor.main([]) == 1
    errors = capsys.readouterr().err
    assert "make models" in errors and "private details" not in errors


def test_invalid_settings_identify_only_the_field(host, monkeypatch, capsys):
    monkeypatch.setenv("ATLAS_DB_PORT", "private details")
    assert doctor.main([]) == 1
    errors = capsys.readouterr().err
    assert "ATLAS_DB_PORT" in errors and "private details" not in errors


def test_missing_compose_plugin(host, capsys):
    host.commands["docker compose version"] = None
    assert doctor.main([]) == 1
    assert "Compose 2.24" in capsys.readouterr().err
