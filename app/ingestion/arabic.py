"""Arabic text normalization.

Every document chunk AND every user question passes through `normalize_arabic()`
so that both sides "speak the same text" before embedding and keyword search.

Each rule below fixes a problem we actually found in our PDFs (Step 2):
  1. Presentation forms (ﻟ ﻌ ﻤ)  -> normal letters      (NFKC)
  2. Persian/Urdu letters (ی ک)   -> Arabic letters (ي ك)
  3. Tatweel / kashida (المـشتغلون) -> removed
  4. Diacritics (تشكيل)            -> removed (optional)
  5. Arabic-Indic digits (٢٠٢٥)    -> 2025
  6. Extra spaces                   -> single space
  7. Invisible direction marks (RLM/LRM, found in OCR output, Step 13) -> removed
"""
from __future__ import annotations

import re
import unicodedata

# Letters that look Arabic but come from Persian/Urdu keyboards or fonts.
# Written as code points (chr(0x...)) so invisible characters stay readable in the source.
_CHAR_MAP = str.maketrans({
    chr(0x06CC): chr(0x064A),  # Farsi yeh (ی) -> Arabic yeh (ي)
    chr(0x06C1): chr(0x0647),  # heh goal  (ہ) -> heh (ه)
    chr(0x06A9): chr(0x0643),  # keheh     (ک) -> kaf (ك)
    chr(0x0640): None,         # tatweel   (ـ) -> removed
    # Arabic-Indic and Extended (Persian) digits -> ASCII digits
    **{chr(0x0660 + d): str(d) for d in range(10)},
    **{chr(0x06F0 + d): str(d) for d in range(10)},
    # invisible direction / joiner marks (OCR and Word documents add them; they break matching)
    **{chr(c): None for c in (0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x061C, 0xFEFF)},
    **{chr(c): None for c in range(0x202A, 0x202F)},   # LRE RLE PDF LRO RLO
    **{chr(c): None for c in range(0x2066, 0x206A)},   # LRI RLI FSI PDI
})

# Harakat, tanween, shadda, sukun, superscript alef, Quranic marks
_DIACRITICS = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
_SPACES = re.compile("[ \t\u00A0]+")


def normalize_arabic(text: str, remove_diacritics: bool = True) -> str:
    """Return a clean, search-friendly version of `text`.

    English text passes through unchanged (apart from whitespace).
    """
    text = unicodedata.normalize("NFKC", text)   # 1. presentation forms
    text = text.translate(_CHAR_MAP)              # 2, 3, 5. letters, tatweel, digits
    if remove_diacritics:
        text = _DIACRITICS.sub("", text)          # 4. diacritics
    text = _SPACES.sub(" ", text)                 # 6. spaces (keeps line breaks)
    return "\n".join(line.strip() for line in text.splitlines()).strip()


# ---------------------------------------------------------------------------
# Visual-order PDFs (found in Step 5)
# Some Arabic PDFs store text in *display* order, so every number and bracket
# comes out mirrored:  "قانون رقم 41 لسنة 5202"  instead of  "قانون رقم 14 لسنة 2025".
# ---------------------------------------------------------------------------
_FOUR_DIGITS = re.compile(r"(?<!\d)\d{4}(?!\d)")
_DIGIT_RUN = re.compile(r"\d+")
_BRACKET_SWAP = str.maketrans("()[]{}", ")(][}{")


def _is_plausible_year(number: str) -> bool:
    return 1900 <= int(number) <= 2099


def has_reversed_digits(text: str) -> bool:
    """Detect a visual-order document by looking at 4-digit numbers.

    If more of them become a plausible year when reversed ("5202" -> "2025")
    than are already plausible years, the document is mirrored.
    """
    numbers = _FOUR_DIGITS.findall(text)
    already_ok = sum(_is_plausible_year(n) for n in numbers)
    ok_if_reversed = sum(_is_plausible_year(n[::-1]) and not _is_plausible_year(n) for n in numbers)
    return ok_if_reversed > already_ok


def fix_visual_order(text: str) -> str:
    """Reverse every digit run and swap bracket pairs (use only on mirrored docs)."""
    text = _DIGIT_RUN.sub(lambda m: m.group()[::-1], text)
    return text.translate(_BRACKET_SWAP)
