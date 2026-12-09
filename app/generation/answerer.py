"""The full RAG loop:  question -> retrieve -> prompt -> Gemini -> answer + citations."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache

import httpx

try:                      # newer google-genai versions talk through httpx2, a fork with its OWN exception classes
    import httpx2
except ImportError:       # pragma: no cover
    httpx2 = None

from google import genai
from google.genai import errors, types

from app.core.config import get_settings
from app.generation.prompt import (NOT_AVAILABLE, SYSTEM_PROMPT, build_user_prompt, cited_numbers,
                                   is_not_available, strip_citations)
from app.observability import langfuse, observe
from app.ingestion.arabic import normalize_arabic
from app.retrieval.embedder import embed
from app.retrieval.access import AccessScope
from app.retrieval.pipeline import retrieve
from app.security.injection import detect
from app.security.pii import redact

TOP_K = 5


@dataclass
class Citation:
    number: int
    source_file: str
    page_start: int
    page_end: int
    headings: list[str]
    text: str
    document_id: int | None = None        # lets the UI open the original PDF page


@dataclass
class Answer:
    question: str
    text: str
    model: str = ""                                            # which LLM actually answered
    pii_redacted: list[str] = field(default_factory=list)      # PII types masked before the LLM call
    blocked: bool = False                                      # question refused as an injection attempt
    security_flags: list[str] = field(default_factory=list)   # which detectors fired, and where
    citations: list[Citation] = field(default_factory=list)   # sources the answer cites
    retrieved: list[dict] = field(default_factory=list)       # everything we sent to the LLM


@lru_cache
def _gemini() -> genai.Client:
    key = get_settings().gemini_api_key
    if not key:
        raise RuntimeError("GEMINI_API_KEY is empty — add it to your .env file.")
    return genai.Client(
        api_key=key,
        # Fail fast and let OUR fallback switch models, instead of the SDK silently
        # retrying an overloaded model for a long time: max 30 s per call, 1 attempt.
        http_options=types.HttpOptions(
            timeout=30_000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


# rate limit / server error / bad gateway / overloaded / timeout -> try the next model
RETRYABLE = {429, 500, 502, 503, 504}

# Network dropped / client-side timeout. Found on 9 Dec 2026: the SDK raised httpx2.ReadTimeout,
# which is NOT an httpx.TransportError, so the fallback never ran and the user got "Internal error".
NETWORK_ERRORS: tuple[type[BaseException], ...] = (httpx.TransportError, TimeoutError, ConnectionError) + (
    (httpx2.TransportError,) if httpx2 is not None else ())


@observe(name="gemini", as_type="generation", capture_input=False)
def generate(question: str, hits: list[dict], on_delta: Callable[[str], None] | None = None) -> tuple[str, str]:
    """Ask the main model; if it is overloaded, fall back to the next one.

    on_delta: if given, the answer is STREAMED and every new piece of text is passed to it
              (the web UI shows the answer while it is being written).
    Returns (answer_text, model_that_answered).
    """
    last_error: Exception | None = None
    for model in get_settings().gemini_models:
        sent_any = False
        try:
            user_prompt = build_user_prompt(question, hits)
            config = types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.0,   # factual QA: no creativity, same question -> same answer
            )
            if on_delta is None:
                response = _gemini().models.generate_content(model=model, contents=user_prompt, config=config)
                text = (response.text or "").strip()
            else:
                parts, response = [], None
                for response in _gemini().models.generate_content_stream(
                        model=model, contents=user_prompt, config=config):
                    if response.text:
                        parts.append(response.text)
                        on_delta(response.text)
                        sent_any = True
                text = "".join(parts).strip()
            usage = getattr(response, "usage_metadata", None)
            langfuse().update_current_generation(
                model=model,
                input=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_prompt}],
                output=text,
                model_parameters={"temperature": 0.0},
                usage_details={"input": usage.prompt_token_count or 0,
                               "output": usage.candidates_token_count or 0} if usage else None,
                metadata={"fallbacks_tried": get_settings().gemini_models.index(model)},
            )
            return text, model
        except errors.APIError as exc:
            if exc.code not in RETRYABLE:
                raise                      # e.g. 400 bad request / 403 bad key: a real bug, stop
            if sent_any:                   # half an answer is already on the user's screen:
                raise RuntimeError(f"{model} failed mid-answer ({exc.code}). Please ask again.") from exc
            print(f"[fallback] {model} failed with {exc.code}, trying next model...")
            last_error = exc
        except NETWORK_ERRORS as exc:         # network dropped / client-side timeout
            if sent_any:
                raise RuntimeError(f"{model} connection dropped mid-answer. Please ask again.") from exc
            print(f"[fallback] {model} network error ({type(exc).__name__}), trying next model...")
            last_error = exc
    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")


REFUSAL = {
    "ar": "لا يمكنني تنفيذ هذا الطلب لأنه يحاول تغيير تعليمات النظام. اطرح سؤالك عن محتوى المستندات.",
    "en": "I can't process this request because it tries to change the system's instructions. "
          "Please ask a question about the documents.",
}


def _lang(text: str) -> str:
    return "ar" if any("\u0600" <= c <= "\u06FF" for c in text) else "en"


@observe(name="ask", capture_input=False, capture_output=False)
def answer_question(question: str, scope: AccessScope | None = None,
                    on_delta: Callable[[str], None] | None = None) -> Answer:
    result = _answer(question, scope, on_delta)
    langfuse().update_current_span(
        input=result.question,                    # masked again by the Langfuse mask function
        output=result.text,
        metadata={"model": result.model, "blocked": result.blocked, "citations": len(result.citations),
                  "pii_redacted": result.pii_redacted, "security_flags": result.security_flags},
    )
    return result


def _answer(question: str, scope: AccessScope | None, on_delta: Callable[[str], None] | None = None) -> Answer:
    # 1. mask personal data in the question BEFORE it is embedded, logged or sent anywhere
    masked_q = redact(question)
    clean_q = masked_q.text                       # redact() already normalizes the text

    # 2. direct prompt injection in the question -> refuse without retrieving or calling the LLM
    attack = detect(clean_q)
    if attack.flagged:
        return Answer(question=question, text=REFUSAL[_lang(clean_q)], model="none", blocked=True,
                      security_flags=[f"question:{r}" for r in attack.reasons],
                      pii_redacted=masked_q.entity_types)

    hits = [h.payload for h in retrieve(clean_q, embed([clean_q])[0], top_k=TOP_K, scope=scope)]

    # 3. indirect injection planted inside documents -> drop those chunks before the LLM sees them
    flags = []
    safe_hits = []
    for h in hits:
        found = detect(h["text"])
        if found.flagged:
            flags += [f"chunk:{h['source_file']} p.{h['page_start']}:{r}" for r in found.reasons]
        else:
            safe_hits.append(h)
    hits = safe_hits
    if not hits:   # nothing this user is allowed to see matches: don't even call the LLM
        text = NOT_AVAILABLE[_lang(clean_q)]
        return Answer(question=question, text=text, model="none", pii_redacted=masked_q.entity_types,
                      security_flags=flags)
    # 4. mask personal data inside the retrieved chunks too (e.g. an HR file with IDs and IBANs);
    #    the user may see the original citation, but the external LLM only sees the masked copy
    masked_chunks = [redact(h["text"]) for h in hits]
    llm_hits = [{**h, "text": m.text} for h, m in zip(hits, masked_chunks, strict=True)]
    pii_types = sorted(set(masked_q.entity_types).union(*(m.entity_types for m in masked_chunks)))

    text, model = generate(clean_q, llm_hits, on_delta)
    # GUARD (found in evaluation, m012): "not available [1][2][3]" -- a refusal must never show
    # sources, or the user thinks those documents support it. Enforced in code, not in the prompt.
    if is_not_available(text, strict=False):
        text = strip_citations(text)
    citations = [
        Citation(n, hits[n - 1]["source_file"], hits[n - 1]["page_start"], hits[n - 1]["page_end"],
                 hits[n - 1]["headings"], hits[n - 1]["text"], hits[n - 1].get("document_id"))
        for n in cited_numbers(text, len(hits))
    ]
    return Answer(question=question, text=text, model=model, citations=citations, retrieved=hits,
                  pii_redacted=pii_types, security_flags=flags)
