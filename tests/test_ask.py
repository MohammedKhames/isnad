"""Tests for POST /ask with a fake answerer (no GPU, no Qdrant, no Gemini needed)."""
import app.api.ask as ask_module
from app.generation.answerer import Answer, Citation


def fake_answer(question: str, scope=None) -> Answer:
    return Answer(
        question=question,
        text="ستة أشهر [1].",
        model="fake-model",
        citations=[Citation(1, "uae_hr_law_en.pdf", 7, 7, ["Article (9)"], "six-month probationary period")],
    )


def test_ask_returns_answer_with_citations(app_env, monkeypatch):
    client, login, _ = app_env
    monkeypatch.setattr(ask_module, "answer_question", fake_answer)
    response = client.post("/ask", json={"question": "ما فترة الاختبار؟"}, headers=login("gulf_employee"))
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "ستة أشهر [1]."
    assert body["citations"][0]["source_file"] == "uae_hr_law_en.pdf"
    assert body["citations"][0]["page_start"] == 7
    assert body["model"] == "fake-model"


def test_empty_question_is_rejected(app_env):
    client, login, _ = app_env
    assert client.post("/ask", json={"question": ""}, headers=login("gulf_employee")).status_code == 422


def test_all_models_down_returns_503(app_env, monkeypatch):
    client, login, _ = app_env

    def boom(question, scope=None):
        raise RuntimeError("All Gemini models failed.")
    monkeypatch.setattr(ask_module, "answer_question", boom)
    assert client.post("/ask", json={"question": "سؤال"}, headers=login("gulf_employee")).status_code == 503
