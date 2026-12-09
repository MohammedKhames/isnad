"""Render one PDF page as a PNG for the source viewer, optionally marking the cited passage."""
from __future__ import annotations

import re
from pathlib import Path

import pymupdf

ZOOM = 1.6                    # ~115 dpi: sharp on screen, ~150-400 KB per page
MARK_COLOR = (0.24, 0.84, 0.64)   # brand mint


class PageOutOfRange(ValueError):
    pass


def _phrases(text: str) -> list[str]:
    """Short, distinctive pieces of the passage. Searching for the whole chunk rarely matches
    (line breaks, hyphenation), but its lines usually do."""
    out = []
    for line in re.split(r"[\n\r]+", text):
        line = " ".join(line.split()).strip(" .:-")
        if len(line) >= 12:
            out.append(line[:70])
        if len(out) == 6:
            break
    return out


def render_page(pdf_path: str | Path, page_number: int, highlight: str | None = None) -> bytes:
    """`page_number` is 1-based, like the citations."""
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(path)
    with pymupdf.open(path) as doc:
        if not 1 <= page_number <= doc.page_count:
            raise PageOutOfRange(page_number)
        page = doc[page_number - 1]
        if highlight:
            for phrase in _phrases(highlight):
                for rect in page.search_for(phrase):
                    mark = page.add_highlight_annot(rect)   # only on this in-memory copy, never saved
                    mark.set_colors(stroke=MARK_COLOR)
                    mark.update(opacity=0.35)
        return page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), annots=True).tobytes("png")
