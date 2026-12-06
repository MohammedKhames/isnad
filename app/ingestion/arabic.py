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
