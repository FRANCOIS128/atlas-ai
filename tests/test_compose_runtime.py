import pytest
from fastapi.testclient import TestClient

from scripts import container_runtime as runtime


def test_only_container_accepts_the_internal_api_name():
    for factory, code in ((runtime.application, 200), (runtime.create_app, 400)):
        client = TestClient(factory())
        assert client.get("/health", headers={"Host": "api:8000"}).status_code == code
        assert client.get("/health", headers={"Host": "elsewhere.invalid"}).status_code == 400
        assert client.get("/health", headers={"Host": "127.0.0.1:8999"}).status_code == 200


def test_container_readiness_rejects_unreachable_model_and_digest_drift(monkeypatch):
    settings = runtime.Settings(compose_worker=True)
    assert settings.ollama_url.startswith("http://host.docker.internal:")
    monkeypatch.setattr(runtime.Ollama, "request", lambda *args: {"models": []})
    with pytest.raises(RuntimeError, match="model"):
        runtime.models(settings)
    entries = [{"name": n, "digest": d} for n, d in runtime.frozen()["models"].items()]
    monkeypatch.setattr(runtime.Ollama, "request", lambda *args: {"models": entries})
    runtime.models(settings)
    entries[-1]["digest"] = "different"
    with pytest.raises(RuntimeError, match="model"):
        runtime.models(settings)


def test_storage_wait_has_a_bound_and_does_not_log_responses():
    calls = []

    def probe():
        calls.append(True)
        raise OSError("sensitive payload")

    with pytest.raises(RuntimeError, match="MinIO") as exc:
        runtime.wait_storage(probe, interval=0, attempts=3)
    assert len(calls) == 3 and "sensitive" not in str(exc.value)
