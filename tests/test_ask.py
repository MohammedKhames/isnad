"""Tests for POST /ask with a fake answerer (no GPU, no Qdrant, no Gemini needed)."""
from fastapi.testclient import TestClient

import app.api.ask as ask_module
from app.generation.answerer import Answer, Citation
from app.main import app

client = TestClient(app)   # no "with" block -> lifespan (model warm-up) does not run


def fake_answer(question: str) -> Answer:
    return Answer(
        question=question,
        text="ستة أشهر [1].",
        model="fake-model",
        citations=[Citation(1, "uae_hr_law_en.pdf", 7, 7, ["Article (9)"], "six-month probationary period")],
    )


def test_ask_returns_answer_with_citations(monkeypatch):
    monkeypatch.setattr(ask_module, "answer_question", fake_answer)
    response = client.post("/ask", json={"question": "ما فترة الاختبار؟"})
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "ستة أشهر [1]."
    assert body["citations"][0]["source_file"] == "uae_hr_law_en.pdf"
    assert body["citations"][0]["page_start"] == 7
    assert body["model"] == "fake-model"


def test_empty_question_is_rejected():
    assert client.post("/ask", json={"question": ""}).status_code == 422


def test_all_models_down_returns_503(monkeypatch):
    def boom(question):
        raise RuntimeError("All Gemini models failed.")
    monkeypatch.setattr(ask_module, "answer_question", boom)
    assert client.post("/ask", json={"question": "سؤال"}).status_code == 503
