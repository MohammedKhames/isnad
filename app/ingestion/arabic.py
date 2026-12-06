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
"""
from __future__ import annotations

import re
import unicodedata

# Letters that look Arabic but come from Persian/Urdu keyboards or fonts
_CHAR_MAP = str.maketrans({
    "ی": "ي",  # ی  Farsi yeh      -> ي
    "ہ": "ه",  # ہ  heh goal       -> ه
    "ک": "ك",  # ک  keheh          -> ك
    "ـ": None,      # ـ  tatweel        -> removed
    # Arabic-Indic and Extended (Persian) digits -> ASCII digits
    **{chr(0x0660 + d): str(d) for d in range(10)},  # ٠١٢٣٤٥٦٧٨٩
    **{chr(0x06F0 + d): str(d) for d in range(10)},  # ۰۱۲۳۴۵۶۷۸۹
})

# Harakat, tanween, shadda, sukun, superscript alef, Quranic marks
_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
_SPACES = re.compile(r"[ \t ]+")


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
