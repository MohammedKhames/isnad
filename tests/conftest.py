"""Shared test setup: a throw-away SQLite database with demo users, and a login helper."""
from __future__ import annotations

import importlib
import os

# Tests must NEVER send traces to Langfuse, whatever .env says (environment variables
# beat .env in pydantic-settings). Set before any app module is imported.
os.environ["LANGFUSE_PUBLIC_KEY"] = ""
os.environ["LANGFUSE_SECRET_KEY"] = ""
os.environ["LANGFUSE_TRACING_ENABLED"] = "false"

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def rules_only_injection(monkeypatch):
    """Unit tests use the rule detector only: no 700 MB classifier download, fast and deterministic."""
    monkeypatch.setenv("INJECTION_MODE", "rules")
    from app.core import config
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()


@pytest.fixture
def app_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL_OVERRIDE", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))

    from app.core import config
    import app.db as db
    config.get_settings.cache_clear()
    db._engine.cache_clear()
    db._session_factory.cache_clear()
    db.init_db()

    from app.core.security import hash_password
    from app.models import User
    with db.get_session() as session:
        for username, tenant, role in [("nile_employee", "nile_co", "employee"),
                                       ("nile_admin", "nile_co", "admin"),
                                       ("gulf_employee", "gulf_co", "employee"),
                                       ("gulf_admin", "gulf_co", "admin")]:
            session.add(User(username=username, password_hash=hash_password("pw"), tenant=tenant, role=role))
        session.commit()

    import app.api.documents as documents
    import app.main as main
    importlib.reload(main)

    queued: list[int] = []
    monkeypatch.setattr(documents.worker, "enqueue_ingestion", queued.append)
    client = TestClient(main.app)

    def login(username: str) -> dict:
        token = client.post("/auth/token", data={"username": username, "password": "pw"}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    yield client, login, queued

    config.get_settings.cache_clear()
    db._engine.cache_clear()
    db._session_factory.cache_clear()
