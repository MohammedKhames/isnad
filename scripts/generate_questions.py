"""Step 9a — Let Gemini draft candidate test questions from our chunks.

For each sampled chunk, Gemini writes ONE question that this chunk answers,
plus the short correct answer. ~40% of questions are written in the OTHER
language than the chunk (Arabic question on an English chunk and vice versa)
to test cross-lingual retrieval.

Output: eval/candidates.csv  ->  open it in Excel and review every row (Step 9b).

Run:
  uv run python scripts/generate_questions.py --n 70
  # balance the set: 10 more questions from each UAE file, written to a new file
  uv run python scripts/generate_questions.py --per-file 10 \
      --files uae_hr_law_en.pdf uae_hr_faq_en.pdf --out eval/candidates_uae.csv
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
import time
from pathlib import Path

from google.genai import errors, types
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings  # noqa: E402
from app.generation.answerer import _gemini  # noqa: E402
from app.ingestion.arabic import normalize_arabic  # noqa: E402
from app.ingestion.chunker import Chunk  # noqa: E402

CHUNKS_DIR = Path("data/processed/chunks")
OUT = Path("eval/candidates.csv")
MIN_TOKENS = 60          # skip tiny chunks (titles, page numbers) — nothing to ask about
CROSS_LINGUAL_SHARE = 0.4
SECONDS_BETWEEN_CALLS = 4  # stay under the free-tier rate limit
SEED = 42                # same seed -> same sample -> reproducible

PROMPT = """You are building a test set for an HR knowledge assistant.
Read the passage and write ONE realistic question an employee could ask,
whose answer is fully contained in this passage.

Rules:
- Write the question in {language}.
- The question must make sense on its own: never say "this passage", "the text", "the article above".
- Name the context when needed (e.g. "in the UAE federal government", "under the Egyptian labour law"),
  because the knowledge base holds several laws.
- Prefer concrete facts: durations, numbers, conditions, who is entitled to what.
- expected_answer: the short correct answer in {language} (one sentence max).
- evidence: copy, WORD FOR WORD from the passage, the shortest sentence or phrase that proves the answer.
  Never translate or paraphrase it. If you cannot find such a phrase, set usable=false.
- If the passage has nothing worth asking (only a title, a list of names, boilerplate), set usable=false.

SOURCE: {source}, page {page}
PASSAGE:
{text}"""


class Draft(BaseModel):
    usable: bool
    question: str
    expected_answer: str
    evidence: str        # verbatim quote from the passage that proves the answer
    question_type: str   # one of: fact, number, condition, list


def evidence_found(evidence: str, chunk_text: str) -> bool:
    """Is the quoted evidence really in the chunk? (catches answers the LLM invented)"""
    squash = lambda t: " ".join(normalize_arabic(t).split())  # noqa: E731 — same cleaning, ignore spacing
    return bool(evidence.strip()) and squash(evidence) in squash(chunk_text)


def already_used_chunk_ids() -> set[str]:
    """Chunks that already have a question in any earlier candidates file."""
    used: set[str] = set()
    for path in Path("eval").glob("candidates*.csv"):
        with path.open(encoding="utf-8-sig", newline="") as f:
            used |= {row["chunk_id"] for row in csv.DictReader(f)}
    return used


def load_chunks() -> list[Chunk]:
    chunks = []
    for jsonl in sorted(CHUNKS_DIR.glob("*.jsonl")):
        for line in jsonl.read_text(encoding="utf-8").splitlines():
            chunk = Chunk.model_validate_json(line)
            if chunk.token_count >= MIN_TOKENS:
                chunks.append(chunk)
    return chunks


def draft_question(chunk: Chunk, language: str) -> Draft | None:
    prompt = PROMPT.format(language=language, source=chunk.source_file,
                           page=chunk.page_start, text=chunk.text)
    for model in get_settings().gemini_models:      # same fallback idea as answerer.py
        try:
            response = _gemini().models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3,
                    response_mime_type="application/json",
                    response_schema=Draft,           # Gemini must return exactly this shape
                ),
            )
            return response.parsed
        except errors.APIError as exc:
            print(f"   {model} failed ({exc.code}), trying next model...")
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=70, help="number of questions (random over all files)")
    parser.add_argument("--per-file", type=int, help="stratified: this many questions PER file instead")
    parser.add_argument("--files", nargs="+", help="only use these source files")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()

    random.seed(SEED)
    used = already_used_chunk_ids()
    chunks = [c for c in load_chunks()
              if c.chunk_id not in used and (not args.files or c.source_file in args.files)]

    if args.per_file:   # stratified sampling: equal share for every file
        by_file: dict[str, list[Chunk]] = {}
        for c in chunks:
            by_file.setdefault(c.source_file, []).append(c)
        sample = []
        for name, group in sorted(by_file.items()):
            picked = random.sample(group, min(args.per_file, len(group)))
            print(f"{name}: {len(group)} unused chunks, picking {len(picked)}")
            sample += picked
    else:
        sample = random.sample(chunks, min(args.n, len(chunks)))
    print(f"\n{len(chunks)} usable unused chunks, drafting {len(sample)} questions...\n")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, chunk in enumerate(sample, start=1):
        cross = random.random() < CROSS_LINGUAL_SHARE
        chunk_lang = "ar" if chunk.language == "ar" else "en"
        q_lang = ({"ar": "en", "en": "ar"}[chunk_lang]) if cross else chunk_lang
        draft = draft_question(chunk, "Arabic" if q_lang == "ar" else "English")
        status = "skip" if draft is None or not draft.usable else "ok"
        print(f"[{i:>3}/{len(sample)}] {status:<4} {chunk.source_file} p.{chunk.page_start}  "
              f"{(draft.question[:70] if draft else '')}")
        if status == "ok":
            grounded = evidence_found(draft.evidence, chunk.text)
            rows.append({
                "keep": "",                          # YOU fill this: y / n
                "evidence_check": "ok" if grounded else "NOT FOUND - check carefully",
                "question": draft.question,
                "expected_answer": draft.expected_answer,
                "question_lang": q_lang,
                "chunk_lang": chunk_lang,
                "cross_lingual": "yes" if q_lang != chunk_lang else "no",
                "question_type": draft.question_type,
                "source_file": chunk.source_file,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "chunk_id": chunk.chunk_id,
                "evidence": draft.evidence,
                "chunk_text": chunk.text[:600],      # so you can check the answer while reviewing
            })
        time.sleep(SECONDS_BETWEEN_CALLS)

    # utf-8-sig = UTF-8 with a BOM, so Excel shows Arabic correctly
    with args.out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n{len(rows)} candidates saved to {args.out}  ->  "
          f"run review_sheet.py {args.out} and review them in Excel (column 'keep').")


if __name__ == "__main__":
    main()
