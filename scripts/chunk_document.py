"""Step 5 — Turn one PDF into chunks and save them as JSONL.

Run:
  uv run python scripts/chunk_document.py data/raw/uae_hr_faq_en.pdf
  uv run python scripts/chunk_document.py data/raw/eg_labor_law_ar.pdf --pages 1 10

Output: data/processed/chunks/<file>.jsonl  (one JSON object per line = one chunk)
"""
from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ingestion.chunker import MAX_TOKENS, chunk_pdf  # noqa: E402

OUT_DIR = Path("data/processed/chunks")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pages", nargs=2, type=int, metavar=("FIRST", "LAST"),
                        help="only process this page range (handy for quick tests)")
    args = parser.parse_args()

    start = time.perf_counter()
    chunks = chunk_pdf(args.pdf, tuple(args.pages) if args.pages else None)
    seconds = time.perf_counter() - start

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{args.pdf.stem}.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(c.model_dump_json() + "\n")

    tokens = [c.token_count for c in chunks]
    print(f"\n{args.pdf.name}: {len(chunks)} chunks in {seconds:.1f} s  ->  {out}")
    print(f"tokens per chunk: min {min(tokens)}, median {statistics.median(tokens):.0f}, "
          f"max {max(tokens)} (limit {MAX_TOKENS})")
    print(f"languages: { {lang: sum(c.language == lang for c in chunks) for lang in ('ar', 'en', 'mixed')} }")

    print("\nFirst 3 chunks:")
    for c in chunks[:3]:
        pages = f"p.{c.page_start}" if c.page_start == c.page_end else f"p.{c.page_start}-{c.page_end}"
        print(f"\n--- chunk {c.chunk_index} | {pages} | {c.language} | {c.token_count} tokens")
        print(f"headings: {c.headings}")
        print(c.text[:250] + ("..." if len(c.text) > 250 else ""))


if __name__ == "__main__":
    main()
