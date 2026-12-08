"""The answer-evaluation logic with a fake Isnad and a fake judge (no LLM calls)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eval_answers as ev  # noqa: E402

from app.evaluation.judge import Claim, Verdict, faithfulness  # noqa: E402
from app.generation.answerer import Answer, Citation  # noqa: E402

ITEM = {"id": "g1", "question": "q", "expected_answer": "6 months", "question_lang": "ar",
        "cross_lingual": True, "answerable": True, "source_file": "uae.pdf", "pages": [7]}


def fake_answer(text, cites):
    return Answer(question="q", text=text, model="fake",
                  citations=[Citation(1, f, p, p, [], "t") for f, p in cites], retrieved=[{"text": "t"}])


def test_faithfulness_is_share_of_supported_claims():
    v = Verdict(claims=[Claim(claim="a", supported=True), Claim(claim="b", supported=False)],
                correctness="partial", reason="")
    assert faithfulness(v) == 0.5


def test_answerable_question_is_judged(monkeypatch):
    monkeypatch.setattr(ev, "answer_with_retry", lambda q: fake_answer("ستة أشهر [1]", [("uae.pdf", 7), ("eg.pdf", 3)]))
    monkeypatch.setattr(ev, "judge", lambda *a, **k: (Verdict(claims=[Claim(claim="6 months", supported=True)],
                                                              correctness="correct", reason="ok"), "judge-m"))
    row = ev.evaluate_one(ITEM, ["judge-m"])
    assert (row["faithfulness"], row["correctness_score"]) == (1.0, 1.0)
    assert row["citation_hit"] and row["citation_precision"] == 0.5


def test_wrong_refusal_counts_as_incorrect_without_judge(monkeypatch):
    monkeypatch.setattr(ev, "answer_with_retry", lambda q: fake_answer("لا تتوفر هذه المعلومة في المستندات المتاحة.", []))
    monkeypatch.setattr(ev, "judge", lambda *a, **k: (_ for _ in ()).throw(AssertionError("judge must not be called")))
    row = ev.evaluate_one(ITEM, ["judge-m"])
    assert row["refused"] and row["correctness_score"] == 0.0


def test_not_in_docs_refusal_is_correct(monkeypatch):
    item = {**ITEM, "answerable": False, "source_file": None, "pages": []}
    monkeypatch.setattr(ev, "answer_with_retry", lambda q: fake_answer("This information is not available in the provided documents.", []))
    assert ev.evaluate_one(item, ["judge-m"])["refusal_correct"]


def test_not_in_docs_rule9_answer_counts_as_correct(monkeypatch):
    # related facts with a citation, but it admits the asked detail is missing -> correct behaviour
    item = {**ITEM, "answerable": False, "source_file": None, "pages": []}
    text = "Remote work is allowed by agreement [1]. The provided documents do not specify a number of days."
    monkeypatch.setattr(ev, "answer_with_retry", lambda q: fake_answer(text, [("uae.pdf", 7)]))
    row = ev.evaluate_one(item, ["judge-m"])
    assert row["admits_unspecified"] and row["refusal_correct"]


def test_not_in_docs_confident_yes_is_wrong(monkeypatch):
    # the m013 failure: a confident "Yes" to a detail the documents never mention
    item = {**ITEM, "answerable": False, "source_file": None, "pages": []}
    monkeypatch.setattr(ev, "answer_with_retry", lambda q: fake_answer("Yes, employees can work from home [1].", [("uae.pdf", 7)]))
    assert not ev.evaluate_one(item, ["judge-m"])["refusal_correct"]
