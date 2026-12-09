"""Admin dashboard: usage, speed, security and document numbers for the admin's own company.

Everything is computed from the saved conversation turns (Step 20b) and the documents table.
Only counts, averages and the text of BLOCKED attempts are shown: ordinary questions stay private.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.api.auth import require_admin
from app.db import get_session
from app.generation.prompt import is_not_available
from app.core.config import get_settings
from app.models import Document, Turn, User

router = APIRouter(prefix="/admin", tags=["admin"])


class DayCount(BaseModel):
    day: date
    questions: int
    blocked: int


class NameCount(BaseModel):
    name: str
    count: int


class BlockedAttempt(BaseModel):
    when: datetime
    username: str
    question: str
    flags: list[str]


class Stats(BaseModel):
    tenant: str
    days: int
    questions: int
    conversations: int
    active_users: int
    avg_latency_ms: int | None
    p95_latency_ms: int | None
    blocked: int
    pii_masked: int                 # questions where personal data was masked before the LLM
    not_in_documents: int           # answered "this is not in the documents"
    fallback_answers: int           # answered by a backup model, not the main one
    per_day: list[DayCount]
    models: list[NameCount]
    top_sources: list[NameCount]    # most cited files
    documents: list[NameCount]      # documents by status
    pages_indexed: int
    chunks_indexed: int
    recent_blocked: list[BlockedAttempt]


def _p95(values: list[int]) -> int | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, round(0.95 * (len(s) - 1)))]


@router.get("/stats", response_model=Stats)
def stats(days: int = Query(30, ge=1, le=365), admin: User = Depends(require_admin)) -> Stats:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    with get_session() as session:
        turns = list(session.scalars(
            select(Turn).where(Turn.tenant == admin.tenant, Turn.created_at >= since).order_by(Turn.created_at)))
        conversations = len(set(t.conversation_id for t in turns))
        docs = list(session.scalars(select(Document).where(Document.tenant == admin.tenant)))

    main_model = get_settings().gemini_models[0]
    answered = [t for t in turns if not t.blocked]
    latencies = [t.latency_ms for t in answered]

    # one bar per day, including days with no questions (a gap is information too)
    today = datetime.now(timezone.utc).date()
    by_day: dict[date, list[int]] = {today - timedelta(days=i): [0, 0] for i in range(min(days, 90) - 1, -1, -1)}
    for t in turns:
        d = t.created_at.date() if t.created_at.tzinfo is None else t.created_at.astimezone(timezone.utc).date()
        if d in by_day:
            by_day[d][0] += 1
            by_day[d][1] += int(t.blocked)

    sources: Counter[str] = Counter()
    recent_blocked: list[BlockedAttempt] = []
    for t in turns:
        payload = json.loads(t.response_json)
        sources.update({c["source_file"] for c in payload.get("citations", [])})   # once per answer
        if t.blocked:
            recent_blocked.append(BlockedAttempt(when=t.created_at, username=t.username,
                                                 question=t.question[:300], flags=payload.get("security_flags", [])))

    models = Counter(t.model for t in answered if t.model and t.model != "none")
    indexed = [d for d in docs if d.status == "indexed"]
    return Stats(
        tenant=admin.tenant,
        days=days,
        questions=len(turns),
        conversations=conversations,
        active_users=len({t.username for t in turns}),
        avg_latency_ms=round(sum(latencies) / len(latencies)) if latencies else None,
        p95_latency_ms=_p95(latencies),
        blocked=sum(t.blocked for t in turns),
        pii_masked=sum(t.pii_count > 0 for t in turns),
        not_in_documents=sum(is_not_available(t.answer, strict=False) for t in answered),
        fallback_answers=sum(1 for t in answered if t.model not in (main_model, "none", "")),
        per_day=[DayCount(day=d, questions=q, blocked=b) for d, (q, b) in by_day.items()],
        models=[NameCount(name=n, count=c) for n, c in models.most_common()],
        top_sources=[NameCount(name=n, count=c) for n, c in sources.most_common(6)],
        documents=[NameCount(name=n, count=c) for n, c in Counter(d.status for d in docs).most_common()],
        pages_indexed=sum(d.pages or 0 for d in indexed),
        chunks_indexed=sum(d.chunks or 0 for d in indexed),
        recent_blocked=list(reversed(recent_blocked))[:10],
    )
