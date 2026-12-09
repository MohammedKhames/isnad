"""Saving and loading chat history (the sidebar).

Each answer is saved after it is produced. Questions are still answered one at a time:
the history is for the user to come back to, it is not sent to the LLM.
"""
from __future__ import annotations

import json

from sqlalchemy import delete, select

from app.db import get_session
from app.models import Conversation, Turn, User, _now

TITLE_CHARS = 60


class ConversationNotFound(LookupError):
    """Missing, or owned by someone else (we answer the same in both cases)."""


def _title_from(question: str) -> str:
    q = " ".join(question.split())
    return q if len(q) <= TITLE_CHARS else q[: TITLE_CHARS - 1].rstrip() + "…"


def get_owned(session, conversation_id: int, user: User) -> Conversation:
    conv = session.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user.id:
        raise ConversationNotFound(conversation_id)
    return conv


def check_owned(conversation_id: int, user: User) -> None:
    with get_session() as session:
        get_owned(session, conversation_id, user)


def save_turn(user: User, conversation_id: int | None, response: dict) -> int:
    """Store one answered question; creates the conversation on the first question. Returns its id."""
    with get_session() as session:
        if conversation_id is None:
            conv = Conversation(user_id=user.id, tenant=user.tenant, title=_title_from(response["question"]))
            session.add(conv)
            session.flush()                 # gives conv.id
        else:
            conv = get_owned(session, conversation_id, user)
        session.add(Turn(
            conversation_id=conv.id,
            username=user.username,
            tenant=user.tenant,
            question=response["question"],
            answer=response["answer"],
            model=response["model"],
            latency_ms=response["latency_ms"],
            blocked=response["blocked"],
            pii_count=len(response["pii_redacted"]),
            response_json=json.dumps(response, ensure_ascii=False),
        ))
        conv.updated_at = _now()            # newest conversation goes to the top of the sidebar
        session.commit()
        return conv.id


def list_for(user: User, limit: int = 100) -> list[Conversation]:
    with get_session() as session:
        stmt = (select(Conversation).where(Conversation.user_id == user.id)
                .order_by(Conversation.updated_at.desc()).limit(limit))
        return list(session.scalars(stmt))


def load(conversation_id: int, user: User) -> tuple[Conversation, list[dict]]:
    with get_session() as session:
        conv = get_owned(session, conversation_id, user)
        turns = session.scalars(select(Turn).where(Turn.conversation_id == conv.id).order_by(Turn.id))
        return conv, [json.loads(t.response_json) for t in turns]


def rename(conversation_id: int, user: User, title: str) -> Conversation:
    with get_session() as session:
        conv = get_owned(session, conversation_id, user)
        conv.title = _title_from(title)
        session.commit()
        return conv


def remove(conversation_id: int, user: User) -> None:
    with get_session() as session:
        conv = get_owned(session, conversation_id, user)
        session.execute(delete(Turn).where(Turn.conversation_id == conv.id))
        session.delete(conv)
        session.commit()
