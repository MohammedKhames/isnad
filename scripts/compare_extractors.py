"""Step 4 — Compare two PDF text extractors on the same page.

  * PyMuPDF : fast, reads the raw text layer in drawing order.
  * Docling : slower, uses layout models to rebuild paragraphs, headings
              and tables in reading order, and exports Markdown.

Both outputs go through the same Arabic normalizer, then we score them with
simple, explainable quality signals.

Run:  uv run python scripts/compare_extractors.py data/raw/eg_labor_law_ar.pdf 3
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import pymupdf
from docling.document_converter import DocumentConverter

# Make the project root importable when running "python scripts/xxx.py"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ingestion.arabic import normalize_arabic  # noqa: E402

OUT_DIR = Path("data/processed/compare")
HEADER_PATTERN = re.compile(r"الجريدة الرسمية|الجر يدة الرسمية")


def extract_pymupdf(pdf: Path, page_no: int) -> tuple[str, float]:
    start = time.perf_counter()
    text = pymupdf.open(pdf)[page_no - 1].get_text("text")
    return normalize_arabic(text), time.perf_counter() - start


def extract_docling(pdf: Path, page_no: int) -> tuple[str, float]:
    start = time.perf_counter()
    result = DocumentConverter().convert(pdf, page_range=(page_no, page_no))
    text = result.document.export_to_markdown()
    return normalize_arabic(text), time.perf_counter() - start


def score(text: str) -> dict:
    """Simple quality signals — lower is better for the first three."""
    tokens = text.split()
    lonely_letters = sum(1 for t in tokens if len(t) == 1 and "؀" <= t <= "ۿ")
    lines = [line for line in text.splitlines() if line.strip()]
    return {
        "lonely Arabic letters (split words)": lonely_letters,
        "lines": len(lines),
        "gazette header present": bool(HEADER_PATTERN.search(text)),
        "headings detected (##)": sum(1 for line in lines if line.startswith("#")),
        "characters": len(text),
    }


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit("Usage: python scripts/compare_extractors.py <pdf> <page_number>")
    pdf, page_no = Path(sys.argv[1]), int(sys.argv[2])
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    results = {}
    for name, extractor in [("pymupdf", extract_pymupdf), ("docling", extract_docling)]:
        print(f"Running {name} ...")
        text, seconds = extractor(pdf, page_no)
        out = OUT_DIR / f"{pdf.stem}_p{page_no}_{name}.{'md' if name == 'docling' else 'txt'}"
        out.write_text(text, encoding="utf-8")
        results[name] = (score(text), seconds, out)

    print(f"\n{'signal':<40} {'PyMuPDF':>10} {'Docling':>10}")
    print("-" * 62)
    for key in results["pymupdf"][0]:
        a, b = results["pymupdf"][0][key], results["docling"][0][key]
        print(f"{key:<40} {str(a):>10} {str(b):>10}")
    print(f"{'seconds':<40} {results['pymupdf'][1]:>10.2f} {results['docling'][1]:>10.2f}")
    print("\nOpen the two files side by side in VS Code:")
    for _, _, path in results.values():
        print(f"  {path}")


if __name__ == "__main__":
    main()
