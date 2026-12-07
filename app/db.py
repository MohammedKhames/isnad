"""Database setup with SQLAlchemy 2.0.

SQLAlchemy maps Python classes to tables (ORM), so we write
`session.get(Document, 7)` instead of raw SQL.
"""
from __future__ import annotations

from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """All table classes inherit from this."""


@lru_cache
def _engine():
    url = get_settings().database_url
    kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True}
    return create_engine(url, **kwargs)


@lru_cache
def _session_factory() -> sessionmaker:
    return sessionmaker(bind=_engine(), expire_on_commit=False)


def get_session() -> Session:
    return _session_factory()()


def init_db() -> None:
    """Create missing tables. (A real migration tool like Alembic comes later.)"""
    from app import models  # noqa: F401 — import so the classes register their tables
    Base.metadata.create_all(_engine())
