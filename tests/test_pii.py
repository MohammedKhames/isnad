"""PII redaction: unit tests + 'nothing personal reaches the LLM' integration test."""
import json
from pathlib import Path

import app.generation.answerer as answerer
from app.security.pii import redact

EG_IBAN = "EG380019000500000000263180002"


def test_all_eval_cases_pass():
    for line in Path("eval/pii_cases.jsonl").read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        found = sorted(entity for entity, _ in redact(case["text"]).found)
        assert found == sorted(case["expected"]), case["id"]


def test_same_value_same_placeholder():
    text = redact("Call +971501234567 or +971501234567, not 0551234567").text
    assert text == "Call <PHONE_1> or <PHONE_1>, not <PHONE_2>"


def test_law_numbers_are_not_pii():
    sentence = "قانون رقم 14 لسنة 2025 والقانون رقم 12 لسنة 2003"
    assert redact(sentence).text == sentence


def test_nothing_personal_reaches_the_llm(monkeypatch):
    sent = {}

    def fake_generate(question, hits, on_delta=None):
        sent["question"], sent["hits"] = question, hits
        return "answer [1]", "fake-model"

    chunk = {"source_file": "hr.pdf", "page_start": 1, "page_end": 1, "headings": [],
             "text": f"Salary of employee 29501011234567 goes to {EG_IBAN}"}
    monkeypatch.setattr(answerer, "embed", lambda texts: [[0.0]])
    monkeypatch.setattr(answerer, "retrieve", lambda *a, **k: [type("H", (), {"payload": chunk})()])
    monkeypatch.setattr(answerer, "generate", fake_generate)

    result = answerer.answer_question("أنا 29501011234567 وتليفوني 01012345678، كم إجازتي؟")

    everything_sent = sent["question"] + json.dumps(sent["hits"], ensure_ascii=False)
    for secret in ("29501011234567", "01012345678", EG_IBAN):
        assert secret not in everything_sent
    assert result.pii_redacted == ["EG_NATIONAL_ID", "IBAN", "PHONE"]
    assert EG_IBAN in result.citations[0].text      # the authorised user still sees the original


def test_langfuse_mask_removes_pii_from_traces():
    from app.observability import _mask
    trace = {"input": "رقمي 29501011234567", "hits": [{"text": f"pay to {EG_IBAN}"}], "n": 3}
    masked = _mask(data=trace)
    assert "29501011234567" not in json.dumps(masked, ensure_ascii=False)
    assert EG_IBAN not in json.dumps(masked, ensure_ascii=False)
    assert masked["n"] == 3
