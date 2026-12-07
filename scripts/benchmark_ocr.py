"""Step 13b — Compare OCR engines on the fake-scanned pages.

Reference = the text layer of the ORIGINAL pages (processed the same way).
Metric    = CER, Character Error Rate = edit distance / reference length.
            0% = perfect, 10% = one wrong character in ten.

Run:
  uv run python scripts/benchmark_ocr.py --original data/raw/eg_labor_law_ar.pdf --pages 52 56 \\
      --scanned data/raw/eg_labor_law_scanned.pdf --engines tesseract easyocr rapidocr
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (EasyOcrOptions, OcrMode, PdfPipelineOptions,
                                                RapidOcrOptions, TesseractCliOcrOptions)
from docling.document_converter import DocumentConverter, PdfFormatOption

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ingestion.arabic import fix_visual_order, has_reversed_digits, normalize_arabic  # noqa: E402

OUT_DIR = Path("data/processed/ocr_benchmark")

ENGINES = {
    # Tesseract: classic open-source OCR, has a trained Arabic model ("ara")
    "tesseract": lambda: TesseractCliOcrOptions(lang=["ara", "eng"], mode=OcrMode.FULL_PAGE),
    # EasyOCR: deep-learning OCR, runs on the GPU, supports Arabic ("ar")
    "easyocr": lambda: EasyOcrOptions(lang=["ar", "en"], mode=OcrMode.FULL_PAGE),
    # RapidOCR: Docling's default — fast, but its default models target Chinese/English
    "rapidocr": lambda: RapidOcrOptions(mode=OcrMode.FULL_PAGE),
}


def convert(pdf: Path, ocr_options=None, page_range=None) -> str:
    options = PdfPipelineOptions(do_ocr=ocr_options is not None)
    if ocr_options is not None:
        options.ocr_options = ocr_options
    converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
    kwargs = {"page_range": page_range} if page_range else {}
    return converter.convert(pdf, **kwargs).document.export_to_text()


def clean(text: str) -> str:
    """Same cleaning as ingestion + compare letters/digits only (layout spacing is not the point)."""
    text = normalize_arabic(text)
    if has_reversed_digits(text):
        text = fix_visual_order(text)
    return "".join(ch for ch in text if ch.isalnum())


def cer(reference: str, hypothesis: str) -> float:
    """Levenshtein distance on characters, divided by the reference length."""
    prev = list(range(len(hypothesis) + 1))
    for i, r in enumerate(reference, start=1):
        cur = [i] + [0] * len(hypothesis)
        for j, h in enumerate(hypothesis, start=1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1] / max(len(reference), 1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--pages", nargs=2, type=int, required=True)
    parser.add_argument("--scanned", type=Path, required=True)
    parser.add_argument("--engines", nargs="+", default=list(ENGINES), choices=list(ENGINES))
    args = parser.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Reading the reference text from the original text layer...")
    reference = clean(convert(args.original, None, tuple(args.pages)))
    print(f"Reference: {len(reference)} characters\n")

    results = []
    for name in args.engines:
        print(f"Running {name} ...")
        start = time.perf_counter()
        try:
            text = convert(args.scanned, ENGINES[name]())
        except Exception as exc:  # noqa: BLE001 — a missing engine should not stop the benchmark
            print(f"  {name} failed: {type(exc).__name__}: {str(exc)[:150]}")
            continue
        seconds = time.perf_counter() - start
        (OUT_DIR / f"{name}.txt").write_text(normalize_arabic(text), encoding="utf-8")
        hyp = clean(text)
        results.append((name, cer(reference, hyp), len(hyp), seconds))

    print(f"\n{'engine':<12} {'CER':>8} {'chars':>8} {'seconds':>8}")
    print("-" * 40)
    for name, error, chars, seconds in sorted(results, key=lambda r: r[1]):
        print(f"{name:<12} {error:>8.1%} {chars:>8} {seconds:>8.1f}")
    print(f"\n(reference has {len(reference)} chars) — OCR texts saved in {OUT_DIR}/")


if __name__ == "__main__":
    main()
