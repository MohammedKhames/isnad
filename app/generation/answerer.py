"""The full RAG loop:  question -> retrieve -> prompt -> Gemini -> answer + citations."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

import httpx

from google import genai
from google.genai import errors, types

from app.core.config import get_settings
from app.generation.prompt import SYSTEM_PROMPT, build_user_prompt, cited_numbers
from app.ingestion.arabic import normalize_arabic
from app.retrieval.embedder import embed
from app.retrieval.access import AccessScope
from app.retrieval.pipeline import retrieve

TOP_K = 5


@dataclass
class Citation:
    number: int
    source_file: str
    page_start: int
    page_end: int
    headings: list[str]
    text: str


@dataclass
class Answer:
    question: str
    text: str
    model: str = ""                                            # which LLM actually answered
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


def generate(question: str, hits: list[dict]) -> tuple[str, str]:
    """Ask the main model; if it is overloaded, fall back to the next one.

    Returns (answer_text, model_that_answered).
    """
    last_error: Exception | None = None
    for model in get_settings().gemini_models:
        try:
            response = _gemini().models.generate_content(
                model=model,
                contents=build_user_prompt(question, hits),
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.0,   # factual QA: no creativity, same question -> same answer
                ),
            )
            return (response.text or "").strip(), model
        except errors.APIError as exc:
            if exc.code not in RETRYABLE:
                raise                      # e.g. 400 bad request / 403 bad key: a real bug, stop
            print(f"[fallback] {model} failed with {exc.code}, trying next model...")
            last_error = exc
        except httpx.TransportError as exc:   # network dropped / client-side timeout
            print(f"[fallback] {model} network error ({type(exc).__name__}), trying next model...")
            last_error = exc
    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")


def answer_question(question: str, scope: AccessScope | None = None) -> Answer:
    clean_q = normalize_arabic(question)
    hits = [h.payload for h in retrieve(clean_q, embed([clean_q])[0], top_k=TOP_K, scope=scope)]
    if not hits:   # nothing this user is allowed to see matches: don't even call the LLM
        lang_ar = any("\u0600" <= c <= "\u06FF" for c in clean_q)
        text = ("لا تتوفر هذه المعلومة في المستندات المتاحة." if lang_ar
                else "This information is not available in the provided documents.")
        return Answer(question=question, text=text, model="none")
    text, model = generate(clean_q, hits)
    citations = [
        Citation(n, hits[n - 1]["source_file"], hits[n - 1]["page_start"], hits[n - 1]["page_end"],
                 hits[n - 1]["headings"], hits[n - 1]["text"])
        for n in cited_numbers(text, len(hits))
    ]
    return Answer(question=question, text=text, model=model, citations=citations, retrieved=hits)
