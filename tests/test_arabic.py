"""Tests for the Arabic normalizer. Examples are taken from our real PDFs.

Run:  uv run pytest tests/test_arabic.py -v
"""
from app.ingestion.arabic import normalize_arabic


def test_presentation_forms_become_normal_letters():
    # how "صاحب العمل" is stored inside eg_labor_law_ar.pdf
    assert normalize_arabic("ﺼﺎﺤﺏ ﺍﻟﻌﻤل") == "صاحب العمل"


def test_persian_yeh_becomes_arabic_yeh():
    assert normalize_arabic("الرسمیة") == "الرسمية"


def test_tatweel_is_removed():
    assert normalize_arabic("المـشتغلون القـانون") == "المشتغلون القانون"


def test_diacritics_are_removed():
    assert normalize_arabic("العَمَلُ") == "العمل"


def test_diacritics_can_be_kept():
    assert normalize_arabic("العَمَلُ", remove_diacritics=False) == "العَمَلُ"


def test_arabic_indic_digits_become_ascii():
    assert normalize_arabic("المادة ١٤ لسنة ٢٠٢٥") == "المادة 14 لسنة 2025"


def test_extra_spaces_are_collapsed():
    assert normalize_arabic("  صاحب    العمل  ") == "صاحب العمل"


def test_english_is_unchanged():
    assert normalize_arabic("Annual leave is 30 days.") == "Annual leave is 30 days."


def test_search_now_matches():
    """The whole point: a user typing 'العمل' must find it in the PDF text."""
    pdf_text = "ﻟﺩﻯ ﺼﺎﺤﺏ ﺍﻟﻌﻤل ﻟﻤﺩﺓ ﺘﺯﻴﺩ ﻋﻠﻰ ﺴﻨﺔ"
    query = "العمل"
    assert query not in pdf_text                      # before: search fails
    assert query in normalize_arabic(pdf_text)        # after: search works
