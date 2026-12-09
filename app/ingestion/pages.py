"""Render one PDF page as an image for the source viewer, marking the cited passage.

Matching is done word by word: the chunk's line breaks rarely match the PDF's, so searching
for whole lines only ever found the first one (found on 9 Dec 2026, UAE law, p.7).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import pymupdf

ZOOM = 2.2                         # ~160 dpi: small print stays readable when the viewer zooms in
MARK_COLOR = (0.24, 0.84, 0.64)    # brand mint
MIN_RUN = 4                        # at least 4 words in a row must match before we mark anything
_TOKEN = re.compile(r"[^\w]+", re.UNICODE)


class PageOutOfRange(ValueError):
    pass


@dataclass
class Rendered:
    png: bytes
    box: tuple[float, float, float, float] | None   # marked area, as fractions of the page (x0, y0, x1, y1)


def _norm(word: str) -> str:
    return _TOKEN.sub("", word).lower()


def _match_words(page: pymupdf.Page, passage: str) -> list[tuple]:
    """Longest run of the passage's words that appears in order on the page (tolerates 1-word gaps)."""
    want = [w for w in (_norm(x) for x in passage.split()) if w]
    words = [w for w in page.get_text("words") if _norm(w[4])]      # (x0, y0, x1, y1, text, block, line, n)
    have = [_norm(w[4]) for w in words]
    best: list[tuple] = []
    for start in range(len(want)):
        if len(want) - start <= len(best):
            break
        for i, token in enumerate(have):
            if token != want[start]:
                continue
            run, j, k = [words[i]], i + 1, start + 1
            while j < len(have) and k < len(want):
                if have[j] == want[k]:
                    run.append(words[j]); j += 1; k += 1
                elif j + 1 < len(have) and have[j + 1] == want[k]:     # extra word on the page
                    j += 1
                elif k + 1 < len(want) and have[j] == want[k + 1]:     # word missing on the page
                    k += 1
                else:
                    break
            if len(run) > len(best):
                best = run
    return best if len(best) >= MIN_RUN else []


MIN_CHARS = 20          # character fallback: a matching run must be at least this long


def _compact(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text) if c.isalnum())


def _match_chars(page: pymupdf.Page, passage: str) -> list[tuple]:
    """Fallback for PDFs whose words come out split or glued (the Egyptian law: 'العما' + 'ل').

    Compare letters only, ignoring spaces, and keep the long runs that match.
    Returns fake 'words' (one per matched character) so _line_rects can group them by line.
    """
    chars: list[tuple] = []        # (x0, y0, x1, y1, ch, block, line, 0) per normalised letter
    for b_no, block in enumerate(page.get_text("rawdict")["blocks"]):
        for l_no, line in enumerate(block.get("lines", [])):
            for span in line["spans"]:
                for ch in span["chars"]:
                    for c in _compact(ch["c"]):          # NFKC can turn one glyph into two letters
                        chars.append((*ch["bbox"], c, b_no, l_no, 0))
    page_text = "".join(c[4] for c in chars)
    want = _compact(passage)
    if not page_text or not want:
        return []
    m = SequenceMatcher(None, page_text, want, autojunk=False)
    out: list[tuple] = []
    for a, _b, size in m.get_matching_blocks():
        if size >= MIN_CHARS:
            out.extend(chars[a:a + size])
    return out


def _line_rects(words: list[tuple]) -> list[pymupdf.Rect]:
    """One rectangle per text line, so the mark looks like a highlighter, not a word cloud."""
    lines: dict[tuple, pymupdf.Rect] = {}
    for x0, y0, x1, y1, _, block, line, _n in words:
        r = pymupdf.Rect(x0, y0, x1, y1)
        key = (block, line)
        lines[key] = lines[key] | r if key in lines else r
    return list(lines.values())


def render_page(pdf_path: str | Path, page_number: int, highlight: str | None = None) -> Rendered:
    """`page_number` is 1-based, like the citations."""
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(path)
    with pymupdf.open(path) as doc:
        if not 1 <= page_number <= doc.page_count:
            raise PageOutOfRange(page_number)
        page = doc[page_number - 1]
        box = None
        if highlight:
            words = _match_words(page, highlight) or _match_chars(page, highlight)
            rects = _line_rects(words)
            for rect in rects:
                mark = page.add_highlight_annot(rect)     # only on this in-memory copy, never saved
                mark.set_colors(stroke=MARK_COLOR)
                mark.update(opacity=0.4)
            if rects:
                u = rects[0]
                for r in rects[1:]:
                    u |= r
                W, H = page.rect.width, page.rect.height
                box = (u.x0 / W, u.y0 / H, u.x1 / W, u.y1 / H)
        png = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), annots=True).tobytes("png")
        return Rendered(png, box)
