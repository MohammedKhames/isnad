"""Step 2 — Look inside PDFs before building anything on top of them.

For every PDF in data/raw/ this script answers, page by page:
  * Does the page have a real text layer, or is it only an image (scanned)?
  * How much of the text is Arabic?
  * Is the Arabic stored as "presentation forms" (glyph shapes like ﻻ ﺍ ﻟ)
    instead of normal letters? That breaks search and embeddings.
  * Does Unicode NFKC normalization fix it?

It also saves the raw text of the first pages to data/processed/ so you can
open it in VS Code and see with your own eyes what the extractor produced.

Run:  uv run python scripts/inspect_pdfs.py
"""
from __future__ import annotations

import sys
import unicodedata
from pathlib import Path

import pymupdf  # PyMuPDF

RAW_DIR = Path("data/raw")
OUT_DIR = Path("data/processed/inspect")
PAGES_TO_SAVE = 3          # save text of the first N pages per document
MIN_CHARS_FOR_TEXT = 50    # fewer characters than this => treat page as image-only


def is_arabic_letter(ch: str) -> bool:
    return "؀" <= ch <= "ۿ"


def is_presentation_form(ch: str) -> bool:
    # Arabic Presentation Forms-A (FB50–FDFF) and -B (FE70–FEFF)
    return "ﭐ" <= ch <= "﷿" or "ﹰ" <= ch <= "﻿"


def analyse_text(text: str) -> dict:
    letters = [c for c in text if c.isalpha()]
    n = len(letters) or 1
    arabic = sum(is_arabic_letter(c) for c in letters)
    pres = sum(is_presentation_form(c) for c in letters)
    fixed = unicodedata.normalize("NFKC", text)
    pres_after = sum(is_presentation_form(c) for c in fixed)
    return {
        "chars": len(text.strip()),
        "arabic_pct": round(100 * (arabic + pres) / n),
        "pres_forms": pres,
        "pres_after_nfkc": pres_after,
    }


def inspect_pdf(path: Path) -> None:
    doc = pymupdf.open(path)
    print(f"\n{'=' * 78}\n{path.name}  —  {doc.page_count} pages\n{'=' * 78}")
    print(f"{'page':>4} | {'type':<7} | {'chars':>6} | {'arabic%':>7} | "
          f"{'pres.forms':>10} | {'after NFKC':>10} | {'images':>6}")
    print("-" * 78)

    totals = {"text": 0, "IMAGE": 0, "BLANK": 0}
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text")
        stats = analyse_text(text)
        n_images = len(page.get_images(full=True))
        if stats["chars"] >= MIN_CHARS_FOR_TEXT:
            page_type = "text"      # enough text
        elif n_images > 0:
            page_type = "IMAGE"     # little text + an image => needs OCR
        else:
            page_type = "BLANK"     # little text, no image => cover or empty page
        totals[page_type] += 1

        if i <= 10 or page_type != "text":  # keep the table short
            print(f"{i:>4} | {page_type:<7} | {stats['chars']:>6} | {stats['arabic_pct']:>6}% | "
                  f"{stats['pres_forms']:>10} | {stats['pres_after_nfkc']:>10} | {n_images:>6}")

        if i <= PAGES_TO_SAVE:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            out = OUT_DIR / f"{path.stem}_p{i}.txt"
            out.write_text(text, encoding="utf-8")

    if doc.page_count > 10:
        print("   ... (only first 10 pages and non-text pages shown)")
    print(f"\nSummary: {totals['text']} text, {totals['IMAGE']} image-only (need OCR), "
          f"{totals['BLANK']} blank pages. Sample text saved to {OUT_DIR}/")


def main() -> None:
    pdfs = sorted(RAW_DIR.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"No PDFs found in {RAW_DIR}/ — put some files there first.")
    for pdf in pdfs:
        inspect_pdf(pdf)


if __name__ == "__main__":
    main()
