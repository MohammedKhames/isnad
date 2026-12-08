"""POST /ask — the main Isnad endpoint.

Request and response are Pydantic models, so FastAPI:
  * validates the input (empty or huge questions are rejected with 422),
  * documents everything automatically at /docs.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.auth import current_user
from app.generation.answerer import answer_question
from app.models import User
from app.observability import propagate_attributes
from app.retrieval.access import AccessScope

router = APIRouter(tags=["ask"])


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000,
                          examples=["كم مدة الإجازة السنوية للعامل؟"])


class CitationOut(BaseModel):
    number: int
    source_file: str
    page_start: int
    page_end: int
    headings: list[str]
    snippet: str = Field(description="first 300 characters of the cited chunk")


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


@router.post("/ask", response_model=AskResponse)
def ask(request: AskRequest, user: User = Depends(current_user)) -> AskResponse:
    # A plain `def` (not async): FastAPI runs it in a worker thread, so the heavy
    # embedding + LLM call does not block other requests.
    start = time.perf_counter()
    try:
        # the scope comes from the verified token, never from the request body
        with propagate_attributes(user_id=user.username, tags=[user.tenant, user.role],
                                  metadata={"tenant": user.tenant}, trace_name="ask"):
            result = answer_question(request.question, scope=AccessScope.for_user(user))
    except RuntimeError as exc:          # e.g. all Gemini models are down
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return AskResponse(
        question=result.question,
        answer=result.text,
        citations=[
            CitationOut(number=c.number, source_file=c.source_file, page_start=c.page_start,
                        page_end=c.page_end, headings=c.headings, snippet=c.text[:300])
            for c in result.citations
        ],
        model=result.model,
        latency_ms=round((time.perf_counter() - start) * 1000),
        pii_redacted=result.pii_redacted,
        blocked=result.blocked,
        security_flags=result.security_flags,
    )
