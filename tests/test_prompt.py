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


def test_rule9_markers_are_in_the_system_prompt():
    # the evaluator detects exactly the phrases the prompt asks for
    from app.generation.prompt import SYSTEM_PROMPT, UNSPECIFIED_MARKERS
    assert all(m in SYSTEM_PROMPT for m in UNSPECIFIED_MARKERS)


def test_judge_sees_file_names(monkeypatch):
    # g035: the judge must see the source header, or naming the law looks "unsupported"
    import app.evaluation.judge as j
    seen = {}

    class FakeModels:
        def generate_content(self, model, contents, config):
            seen["prompt"] = contents
            raise RuntimeError("stop here")

    monkeypatch.setattr(j, "_gemini", lambda: type("C", (), {"models": FakeModels()})())
    try:
        j.judge("q", "a", HITS, "answer", ["m"])
    except RuntimeError:
        pass
    assert "(eg_labor_law_ar.pdf, p.42" in seen["prompt"]


def test_refusal_detection_strict_and_lenient():
    from app.generation.prompt import is_not_available
    m007 = "هذه المعلومة غير متوفرة في المستندات المتاحة، حيث إن قانون العمل المصري هو المطبق."
    assert is_not_available("لا تتوفر هذه المعلومة في المستندات المتاحة.")
    assert not is_not_available(m007) and is_not_available(m007, strict=False)
    assert not is_not_available("The probation period is six months [1].", strict=False)


def test_refusal_never_keeps_citations(monkeypatch):
    # m012: "not available [1][2][3]" must reach the user without sources
    import app.generation.answerer as answerer
    hit = {"source_file": "eg.pdf", "page_start": 1, "page_end": 1, "headings": [], "text": "نص"}
    monkeypatch.setattr(answerer, "retrieve", lambda *a, **k: [type("H", (), {"payload": hit})()] * 3)
    monkeypatch.setattr(answerer, "embed", lambda texts: [[0.0]])
    monkeypatch.setattr(answerer, "generate", lambda q, hits, on_delta=None:
                        ("This information is not available in the provided documents. [1][2][3]", "m"))
    result = answerer.answer_question("What health insurance do workers get?")
    assert result.citations == [] and "[" not in result.text
