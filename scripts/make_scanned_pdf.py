"""Step 13a — Turn pages of a normal PDF into a realistic "scanned" PDF.

Each page becomes a grey-scale IMAGE (no text layer) with scanner artefacts:
slight rotation, blur, noise and lower resolution. Because we keep the
original text-layer PDF, we know the exact correct text -> we can MEASURE
how well each OCR engine reads it.

Run:
  uv run python scripts/make_scanned_pdf.py data/raw/eg_labor_law_ar.pdf --pages 52 56 \\
      --out data/raw/eg_labor_law_scanned.pdf
"""
from __future__ import annotations

import argparse
import io
import random
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageFilter

DPI = 150          # office scanners often use 150–200 dpi
SEED = 7


def scan_like(img: Image.Image, rng: random.Random) -> Image.Image:
    img = img.convert("L")                                            # grey-scale
    img = img.rotate(rng.uniform(-1.2, 1.2), expand=False, fillcolor=255)  # page not perfectly straight
    img = img.filter(ImageFilter.GaussianBlur(radius=0.6))            # slightly out of focus
    arr = np.asarray(img).astype(np.int16)
    noise = np.random.default_rng(SEED).normal(0, 12, arr.shape)      # sensor / paper noise
    return Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pages", nargs=2, type=int, required=True, metavar=("FIRST", "LAST"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    rng = random.Random(SEED)
    src = pymupdf.open(args.pdf)
    out = pymupdf.open()
    for page_no in range(args.pages[0], args.pages[1] + 1):
        page = src[page_no - 1]
        pix = page.get_pixmap(dpi=DPI)
        img = scan_like(Image.open(io.BytesIO(pix.tobytes("png"))), rng)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=70)                      # scanners save lossy JPEGs
        new_page = out.new_page(width=page.rect.width, height=page.rect.height)
        new_page.insert_image(new_page.rect, stream=buf.getvalue())

    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.save(args.out)
    text_chars = sum(len(p.get_text().strip()) for p in out)
    print(f"{out.page_count} pages -> {args.out}  (text-layer characters: {text_chars}, should be 0)")


if __name__ == "__main__":
    main()
