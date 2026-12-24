import json
import socket
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.demo_stack import DemoStack


@pytest.fixture
def docker(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ("DOCKER_HOST", "ATLAS_DEMO_OFFSET", "ATLAS_OLLAMA_PORT"):
        monkeypatch.delenv(key, raising=False)
    state = SimpleNamespace(
        busy=set(),
        owner=None,
        calls=[],
        volumes="",
        containers="",
        endpoint="unix:///var/run/docker.sock",
    )

    def run(args, **kwargs):
        kind = args[1]
        if kind == "compose":
            state.calls.append((args, kwargs["env"]))
            result = ""
        elif kind == "volume":
            prefix = next(arg.removeprefix("name=") for arg in args if arg.startswith("name="))
            selected = next((x for x in args if x.startswith("label=")), None)
            result = (
                state.volumes if selected in (None, f"label=org.atlas.demo={state.owner}") else ""
            )
            result = "\n".join(line for line in result.splitlines() if prefix in line)
        elif kind == "network":
            result = ""
        elif kind == "ps":
            result = state.containers
        else:
            assert kind == "context"
            result = state.endpoint
        return subprocess.CompletedProcess(args, 0, result, "")

    def bind(sock, address):
        assert address[0] == "127.0.0.1"
        if address[1] in state.busy:
            raise OSError

    monkeypatch.setattr(socket.socket, "bind", bind)
    monkeypatch.setattr(subprocess, "run", run)
    return state


@pytest.mark.parametrize("name", ["", "a", "atlas-ai", "../reader", "a" * 22, "Mixed"])
def test_invalid_demo_names_are_rejected(name):
    with pytest.raises(ValueError):
        DemoStack(name)


def test_start_restart_and_stop_use_only_demo_settings(docker, monkeypatch):
    for key, value in {
        "ATLAS_DEMO_OFFSET": "10",
        "ATLAS_OLLAMA_PORT": "11445",
        "ATLAS_DB_NAME": "atlas_private",
        "ATLAS_COMPOSE_WORKER": "true",
        "ATLAS_RETRIEVAL_STRATEGY": "rerank",
        "PORT": "8888",
        "COMPOSE_PROJECT_NAME": "private",
        "COMPOSE_FILE": "other.yml",
    }.items():
        monkeypatch.setenv(key, value)
    stack = DemoStack("reader")
    assert stack.url == "http://127.0.0.1:33187"
    assert stack.settings.db_name == "atlas" and stack.settings.db_port == 55887
    assert stack.settings.force_dense and not stack.settings.compose_worker
    stack.start()
    DemoStack("reader").restart()
    stack.stop()
    assert len(docker.calls) == 4
    for (args, env), action in zip(docker.calls, ["up", "stop", "up", "stop"], strict=True):
        assert args[args.index("--project-name") + 1] == "atlas_demo_reader"
        assert args[args.index("--env-file") + 1] == "/dev/null"
        assert args[args.index("--profile") + 1] == "stack"
        assert action in args and "down" not in args
        assert "COMPOSE_FILE" not in env and "COMPOSE_PROJECT_NAME" not in env
        assert env["ATLAS_OLLAMA_PORT"] == "11445" and env["ATLAS_FORCE_DENSE"] == "true"
        assert [
            env[key]
            for key in (
                "PORT",
                "ATLAS_PORT",
                "ATLAS_DB_PORT",
                "ATLAS_REDIS_PORT",
                "ATLAS_MINIO_PORT",
            )
        ] == ["33187", "38187", "55887", "16487", "19187"]
    assert "--build" in docker.calls[0][0] and "--build" not in docker.calls[2][0]
    assert Path(".cache/local-minio.env").is_file()


def test_refuse_foreign_volumes_and_unknown_stop(docker):
    docker.volumes = "atlas_demo_reader_postgres-data"
    for action in ("start", "stop"):
        with pytest.raises(RuntimeError):
            getattr(DemoStack("reader"), action)()
    assert not docker.calls


def test_refuse_remote_context(docker):
    docker.endpoint = "ssh://other-host"
    with pytest.raises(RuntimeError):
        DemoStack("reader").start()
    assert not docker.calls


@pytest.mark.parametrize("offset", ["-1", "1001", "x"])
def test_invalid_offset_rejected(docker, monkeypatch, offset):
    monkeypatch.setenv("ATLAS_DEMO_OFFSET", offset)
    with pytest.raises(ValueError):
        DemoStack("reader")


def test_ollama_port_cannot_alias_a_demo_service(docker, monkeypatch):
    monkeypatch.setenv("ATLAS_OLLAMA_PORT", "033177")
    with pytest.raises(ValueError):
        DemoStack("reader")


def test_only_reuse_ports_and_volumes_matching_the_same_demo(docker):
    stack = DemoStack("reader")
    docker.busy.add(33177)
    with pytest.raises(RuntimeError, match="ATLAS_DEMO_OFFSET"):
        stack.start()
    assert not stack.marker.exists() and not docker.calls

    docker.busy.clear()
    stack.start()
    config = json.loads(stack.marker.read_text())
    docker.owner = config["volumes"]["postgres-data"]["labels"]["org.atlas.demo"]
    docker.containers = f"{docker.owner}|web|127.0.0.1:33177->3000/tcp"
    docker.volumes = "atlas_demo_reader_postgres-data"
    docker.busy.add(33177)
    DemoStack("reader").start()
    docker.owner = "foreign"
    with pytest.raises(RuntimeError):
        stack.stop()
    assert len(docker.calls) == 2


def test_marker_cannot_authorize_another_checkout_or_modify_compose(docker, tmp_path, monkeypatch):
    stack = DemoStack("reader")
    stack.start()
    original = stack.marker.read_text()
    other = tmp_path / "other"
    (other / ".cache").mkdir(parents=True)
    monkeypatch.chdir(other)
    (other / stack.marker).write_text(original)
    with pytest.raises(RuntimeError):
        DemoStack("reader").stop()
    monkeypatch.chdir(tmp_path)
    modified = json.loads(original)
    modified["services"]["db"]["image"] = "another-image"
    stack.marker.write_text(json.dumps(modified))
    with pytest.raises(RuntimeError):
        stack.start()
    stack.marker.write_text("invalid")
    with pytest.raises(RuntimeError):
        stack.start()
    assert len(docker.calls) == 1


def test_restart_accepts_closed_connections_but_rejects_listeners():
    from scripts.demo_stack import check_port

    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        _, port = server.getsockname()
        server.listen()
        with pytest.raises(OSError):
            check_port(port)
        with socket.create_connection(server.getsockname(), timeout=2) as client:
            connection, _ = server.accept()
            connection.close()
            assert client.recv(1) == b""
    check_port(port)
