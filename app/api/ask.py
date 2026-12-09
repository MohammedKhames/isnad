"""POST /ask and POST /ask/stream — the main Isnad endpoints.

Request and response are Pydantic models, so FastAPI:
  * validates the input (empty or huge questions are rejected with 422),
  * documents everything automatically at /docs.
"""
from __future__ import annotations

import json
import queue
import threading
import time
import traceback
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app import conversations as history
from app.api.auth import current_user
from app.generation.answerer import Answer, answer_question
from app.models import User
from app.observability import propagate_attributes
from app.retrieval.access import AccessScope

router = APIRouter(tags=["ask"])


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000,
                          examples=["كم مدة الإجازة السنوية للعامل؟"])
    conversation_id: int | None = Field(None, description="add to this conversation; empty = start a new one")


class CitationOut(BaseModel):
    number: int
    source_file: str
    page_start: int
    page_end: int
    headings: list[str]
    snippet: str = Field(description="first 300 characters of the cited chunk")
    document_id: int | None = Field(None, description="for GET /documents/{id}/pages/{page}")


class AskResponse(BaseModel):
    question: str
    answer: str
    citations: list[CitationOut]
    model: str
    latency_ms: int
    pii_redacted: list[str] = Field(default_factory=list,
                                    description="types of personal data masked before calling the LLM")
    blocked: bool = Field(False, description="true if the question was refused as a prompt-injection attempt")
    security_flags: list[str] = Field(default_factory=list, description="which injection detectors fired")
    conversation_id: int | None = Field(None, description="the conversation this answer was saved in")


def _to_response(result: Answer, start: float) -> AskResponse:
    return AskResponse(
        question=result.question,
        answer=result.text,
        citations=[
            CitationOut(number=c.number, source_file=c.source_file, page_start=c.page_start,
                        page_end=c.page_end, headings=c.headings, snippet=c.text[:300],
                        document_id=c.document_id)
            for c in result.citations
        ],
        model=result.model,
        latency_ms=round((time.perf_counter() - start) * 1000),
        pii_redacted=result.pii_redacted,
        blocked=result.blocked,
        security_flags=result.security_flags,
    )


def _check_conversation(request: AskRequest, user: User) -> None:
    if request.conversation_id is not None:
        try:
            history.check_owned(request.conversation_id, user)
        except history.ConversationNotFound:
            raise HTTPException(status_code=404, detail="Conversation not found") from None


def _save(response: AskResponse, request: AskRequest, user: User) -> AskResponse:
    """Store the answer in the user's history. A history failure must never lose the answer."""
    try:
        response.conversation_id = history.save_turn(user, request.conversation_id, response.model_dump())
    except Exception as exc:
        print(f"[ask] could not save history: {exc!r}")
    return response


def _run(question: str, user: User, on_delta=None) -> Answer:
    # the scope comes from the verified token, never from the request body
    with propagate_attributes(user_id=user.username, tags=[user.tenant, user.role],
                              metadata={"tenant": user.tenant}, trace_name="ask"):
        return answer_question(question, scope=AccessScope.for_user(user), on_delta=on_delta)


@router.post("/ask", response_model=AskResponse)
def ask(request: AskRequest, user: User = Depends(current_user)) -> AskResponse:
    # A plain `def` (not async): FastAPI runs it in a worker thread, so the heavy
    # embedding + LLM call does not block other requests.
    _check_conversation(request, user)
    start = time.perf_counter()
    try:
        result = _run(request.question, user)
    except RuntimeError as exc:          # e.g. all Gemini models are down
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return _save(_to_response(result, start), request, user)


def _sse(event: str, data: dict) -> str:
    """One Server-Sent Event. JSON keeps newlines inside the answer safe."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/ask/stream")
def ask_stream(request: AskRequest, user: User = Depends(current_user)) -> StreamingResponse:
    """Same as /ask, but the answer arrives word by word (Server-Sent Events).

    Events:  delta {"text": "..."}  (many)  ->  done {AskResponse}   or   error {"detail": "..."}

    The RAG pipeline runs in its own thread and pushes events into a queue; the response just
    forwards them. This keeps the pipeline (and its Langfuse trace) ordinary synchronous code.
    """
    _check_conversation(request, user)
    start = time.perf_counter()
    events: queue.Queue[tuple[str, dict]] = queue.Queue()

    def work() -> None:
        try:
            result = _run(request.question, user, on_delta=lambda t: events.put(("delta", {"text": t})))
            events.put(("done", _save(_to_response(result, start), request, user).model_dump()))
        except RuntimeError as exc:                     # all models down / failed mid-answer
            events.put(("error", {"detail": str(exc)}))
        except Exception as exc:                        # never leave the browser waiting forever
            print(f"[ask/stream] unexpected error: {exc!r}")
            traceback.print_exc()                       # show WHERE it happened, not only what
            events.put(("error", {"detail": "Internal error while answering."}))

    threading.Thread(target=work, daemon=True).start()

    def stream() -> Iterator[str]:
        while True:
            event, data = events.get()
            yield _sse(event, data)
            if event in ("done", "error"):
                return

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
