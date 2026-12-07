"""Tests for prompt building and citation parsing (no API call needed)."""
from app.generation.prompt import build_user_prompt, cited_numbers

HITS = [
    {"source_file": "uae_hr_law_en.pdf", "page_start": 7, "page_end": 7,
     "headings": ["Article (9): Probationary Period"], "text": "six-month probationary period"},
    {"source_file": "eg_labor_law_ar.pdf", "page_start": 42, "page_end": 42,
     "headings": ["مادة ( 90 ) :"], "text": "لمدة لا تزيد على ثلاثة أشهر"},
]


def test_sources_are_numbered_with_file_and_page():
    prompt = build_user_prompt("ما فترة الاختبار؟", HITS)
    assert "[1] (uae_hr_law_en.pdf, p.7" in prompt
    assert "[2] (eg_labor_law_ar.pdf, p.42" in prompt
    assert prompt.endswith("QUESTION: ما فترة الاختبار؟")
    assert prompt.startswith("<sources>")


def test_cited_numbers_in_order_without_duplicates():
    assert cited_numbers("ستة أشهر [1]. وفي مصر ثلاثة [2][1].", 2) == [1, 2]


def test_invalid_citations_are_ignored():
    # the model "cited" a source that does not exist -> we must not trust it
    assert cited_numbers("Answer [7] and [0].", 2) == []


def test_no_citations():
    assert cited_numbers("لا تتوفر هذه المعلومة في المستندات المتاحة.", 5) == []
