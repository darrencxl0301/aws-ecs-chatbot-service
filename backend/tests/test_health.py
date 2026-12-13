from fastapi.testclient import TestClient

from backend.api.config import Settings
from backend.api.main import create_app


def test_healthz_ok(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_ok_when_database_reachable(client):
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readyz_unavailable_when_database_down_but_healthz_still_ok(tmp_path):
    broken = Settings(database_url="sqlite:////nonexistent-dir/db.sqlite", llm_provider="mock")
    with TestClient(create_app(broken)) as client:
        assert client.get("/readyz").status_code == 503
        # Liveness must not depend on the database.
        assert client.get("/healthz").status_code == 200


def test_response_carries_request_id(client):
    response = client.get("/healthz")
    assert len(response.headers["x-request-id"]) == 32
