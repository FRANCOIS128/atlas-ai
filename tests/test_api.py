import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from atlas.main import create_app


def test_health(monkeypatch):
    monkeypatch.setenv("ATLAS_DB_PORT", "1")
    with TestClient(create_app()) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "atlas-ai"}


@pytest.mark.parametrize("key,value", [("PORT", "65536"), ("LOG_LEVEL", "private-value")])
def test_invalid_settings_rejected_without_echoing_values(monkeypatch, key, value):
    monkeypatch.setenv(f"ATLAS_{key}", value)
    with pytest.raises(ValidationError) as error:
        create_app()
    assert value not in str(error.value)


def test_database_outage_does_not_break_liveness(monkeypatch):
    monkeypatch.setenv("ATLAS_DB_PORT", "1")
    with TestClient(create_app()) as client:
        assert client.get("/health").status_code == 200
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}
