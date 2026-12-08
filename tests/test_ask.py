"""Tests for POST /ask with a fake answerer (no GPU, no Qdrant, no Gemini needed)."""
import app.api.ask as ask_module
from app.generation.answerer import Answer, Citation


def fake_answer(question: str, scope=None, on_delta=None) -> Answer:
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

    def boom(question, scope=None, on_delta=None):
        raise RuntimeError("All Gemini models failed.")
    monkeypatch.setattr(ask_module, "answer_question", boom)
    assert client.post("/ask", json={"question": "سؤال"}, headers=login("gulf_employee")).status_code == 503


def parse_sse(text: str) -> list[tuple[str, dict]]:
    import json
    out = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_stream_sends_deltas_then_done(app_env, monkeypatch):
    client, login, _ = app_env

    def streaming_fake(question, scope=None, on_delta=None):
        for piece in ["ستة ", "أشهر ", "[1]."]:
            on_delta(piece)
        return fake_answer(question)
    monkeypatch.setattr(ask_module, "answer_question", streaming_fake)
    r = client.post("/ask/stream", json={"question": "ما فترة الاختبار؟"}, headers=login("gulf_employee"))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    assert [e for e, _ in events] == ["delta", "delta", "delta", "done"]
    assert "".join(d["text"] for e, d in events if e == "delta") == "ستة أشهر [1]."
    assert events[-1][1]["citations"][0]["page_start"] == 7


def test_stream_reports_errors_as_event(app_env, monkeypatch):
    client, login, _ = app_env

    def boom(question, scope=None, on_delta=None):
        raise RuntimeError("All Gemini models failed.")
    monkeypatch.setattr(ask_module, "answer_question", boom)
    events = parse_sse(client.post("/ask/stream", json={"question": "سؤال"}, headers=login("gulf_employee")).text)
    assert events == [("error", {"detail": "All Gemini models failed."})]


def test_stream_requires_login(app_env):
    client, _, _ = app_env
    assert client.post("/ask/stream", json={"question": "سؤال"}).status_code == 401
