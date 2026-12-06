"""First tests. Run with:  uv run pytest -v"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["app"] == "Isnad"


def test_health_reports_every_service():
    body = client.get("/health").json()
    assert set(body["services"]) == {"qdrant", "postgres", "redis"}
    assert body["status"] in {"ok", "degraded"}
