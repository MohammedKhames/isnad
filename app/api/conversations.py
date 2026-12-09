"""Chat history for the sidebar: list, open, rename, delete. A user only ever sees their own."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app import conversations as store
from app.api.auth import current_user
from app.models import User

router = APIRouter(prefix="/conversations", tags=["conversations"])


class ConversationOut(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationOut):
    turns: list[dict] = Field(description="the saved /ask responses, oldest first")


class RenameRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)


def _out(c) -> ConversationOut:
    return ConversationOut(id=c.id, title=c.title, created_at=c.created_at, updated_at=c.updated_at)


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Conversation not found")


@router.get("", response_model=list[ConversationOut])
def list_conversations(user: User = Depends(current_user)) -> list[ConversationOut]:
    return [_out(c) for c in store.list_for(user)]


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: int, user: User = Depends(current_user)) -> ConversationDetail:
    try:
        conv, turns = store.load(conversation_id, user)
    except store.ConversationNotFound:
        raise _not_found() from None
    return ConversationDetail(**_out(conv).model_dump(), turns=turns)


@router.patch("/{conversation_id}", response_model=ConversationOut)
def rename_conversation(conversation_id: int, body: RenameRequest, user: User = Depends(current_user)) -> ConversationOut:
    try:
        return _out(store.rename(conversation_id, user, body.title))
    except store.ConversationNotFound:
        raise _not_found() from None


@router.delete("/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, user: User = Depends(current_user)) -> Response:
    try:
        store.remove(conversation_id, user)
    except store.ConversationNotFound:
        raise _not_found() from None
    return Response(status_code=204)
