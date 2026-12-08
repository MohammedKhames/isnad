"""LLM-as-a-judge for answer quality, RAGAS-style metrics in ONE call per question.

RAGAS needs ~10 LLM calls per question (claim extraction, NLI per claim, a call per
context...). On a free tier that is ~1000 calls for our gold set, so we ask the judge
for everything at once with a strict JSON schema:

  faithfulness       = supported claims / all claims        (is every claim in the sources?)
  answer_correctness = correct 1.0 | partial 0.5 | incorrect 0.0   (vs. the expected answer)
"""
from __future__ import annotations

import time

from google.genai import errors, types
from pydantic import BaseModel

from app.generation.answerer import RETRYABLE, _gemini
from app.generation.prompt import format_sources
from app.security.pii import redact

JUDGE_PROMPT = """You are a strict evaluator of a question-answering system over HR and labour-law documents.

Do two things:
1. Split the ANSWER into short atomic factual claims (ignore citation markers like [1] and
   ignore polite phrases). For each claim decide if it is SUPPORTED by the SOURCES
   (stated or directly implied there). Anything not in the sources is unsupported, even if true.
   The source header (file name, pages, section) counts as part of the source: naming the law or
   article a fact comes from is supported when the header shows it.
2. Compare the ANSWER with the EXPECTED ANSWER:
   - "correct"  : contains the expected key facts (extra correct detail is fine)
   - "partial"  : some key facts right, some missing or wrong
   - "incorrect": the key facts are wrong or missing
   The answer and expected answer may be in different languages; compare meaning, not wording.

QUESTION: {question}

EXPECTED ANSWER: {expected}

SOURCES:
{sources}

ANSWER:
{answer}"""


class Claim(BaseModel):
    claim: str
    supported: bool


class Verdict(BaseModel):
    claims: list[Claim]
    correctness: str        # correct | partial | incorrect
    reason: str


CORRECTNESS_SCORE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}


def judge(question: str, expected: str, sources: list[dict], answer: str, models: list[str],
          max_waits: int = 5) -> tuple[Verdict, str]:
    """Return (verdict, judge_model). Waits and retries when every model is rate-limited."""
    # the judge is an external LLM too: it only gets PII-masked text
    # same view of the sources the answerer had (file, pages, section), so naming the law is not "unsupported"
    source_text = redact(format_sources(sources)).text if sources else "(none)"
    prompt = JUDGE_PROMPT.format(question=redact(question).text, expected=expected,
                                 sources=source_text, answer=redact(answer).text)
    for attempt in range(max_waits + 1):
        for model in models:
            try:
                response = _gemini().models.generate_content(
                    model=model, contents=prompt,
                    config=types.GenerateContentConfig(temperature=0.0, response_mime_type="application/json",
                                                       response_schema=Verdict),
                )
                return response.parsed, model
            except errors.APIError as exc:
                if exc.code not in RETRYABLE:
                    raise
        if attempt < max_waits:
            print("   [judge] all models rate-limited, waiting 60 s...")
            time.sleep(60)
    raise RuntimeError("Judge: all models still rate-limited.")


def faithfulness(verdict: Verdict) -> float | None:
    if not verdict.claims:
        return None
    return sum(c.supported for c in verdict.claims) / len(verdict.claims)
