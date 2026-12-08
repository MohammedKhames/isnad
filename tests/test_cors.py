"""The Next.js UI (localhost:3000) must be allowed to call the API; other sites must not."""
from fastapi.testclient import TestClient

from app.main import app


def preflight(origin: str):
    return TestClient(app).options("/auth/token", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST"})


def test_ui_origin_is_allowed():
    r = preflight("http://localhost:3000")
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_unknown_origin_is_not_allowed():
    assert "access-control-allow-origin" not in preflight("https://evil.example").headers
