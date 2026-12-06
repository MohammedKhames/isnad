"""Health endpoint: checks that every service Isnad depends on is reachable."""
import time

import psycopg
import redis
from fastapi import APIRouter
from qdrant_client import QdrantClient

from app.core.config import get_settings

router = APIRouter(tags=["health"])


def _timed(check) -> dict:
    """Run one check, return its status and how long it took (ms)."""
    start = time.perf_counter()
    try:
        detail = check()
        status = "up"
    except Exception as exc:  # any failure means the service is down
        detail, status = f"{type(exc).__name__}: {exc}"[:200], "down"
    return {
        "status": status,
        "latency_ms": round((time.perf_counter() - start) * 1000, 1),
        "detail": detail,
    }


def check_qdrant() -> str:
    client = QdrantClient(url=get_settings().qdrant_url, timeout=2)
    collections = client.get_collections().collections
    return f"{len(collections)} collection(s)"


def check_postgres() -> str:
    with psycopg.connect(get_settings().postgres_dsn, connect_timeout=2) as conn:
        version = conn.execute("SELECT version()").fetchone()[0]
    return version.split(",")[0]


def check_redis() -> str:
    client = redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)
    client.ping()
    return "PONG"


@router.get("/health")
def health() -> dict:
    services = {
        "qdrant": _timed(check_qdrant),
        "postgres": _timed(check_postgres),
        "redis": _timed(check_redis),
    }
    all_up = all(s["status"] == "up" for s in services.values())
    return {"status": "ok" if all_up else "degraded", "services": services}
