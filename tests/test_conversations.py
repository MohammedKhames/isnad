"""Chat history: saved per user, follow-ups join the same conversation, nobody sees other users' chats."""
import app.api.ask as ask_module
from tests.test_ask import fake_answer, parse_sse


def ask(client, headers, question, conversation_id=None):
    body = {"question": question}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    return client.post("/ask", json=body, headers=headers)


def test_first_question_creates_conversation_and_follow_up_joins_it(app_env, monkeypatch):
    client, login, _ = app_env
    monkeypatch.setattr(ask_module, "answer_question", fake_answer)
    h = login("gulf_employee")
    first = ask(client, h, "ما فترة الاختبار؟").json()
    cid = first["conversation_id"]
    assert cid is not None
    second = ask(client, h, "وهل يمكن تمديدها؟", cid).json()
    assert second["conversation_id"] == cid

    listed = client.get("/conversations", headers=h).json()
    assert [c["id"] for c in listed] == [cid]
    assert listed[0]["title"] == "ما فترة الاختبار؟"

    detail = client.get(f"/conversations/{cid}", headers=h).json()
    assert [t["question"] for t in detail["turns"]] == ["ما فترة الاختبار؟", "وهل يمكن تمديدها؟"]
    assert detail["turns"][0]["citations"][0]["page_start"] == 7


def test_stream_saves_and_returns_conversation_id(app_env, monkeypatch):
    client, login, _ = app_env
    monkeypatch.setattr(ask_module, "answer_question", fake_answer)
    h = login("gulf_employee")
    events = parse_sse(client.post("/ask/stream", json={"question": "سؤال"}, headers=h).text)
    cid = events[-1][1]["conversation_id"]
    assert client.get(f"/conversations/{cid}", headers=h).json()["turns"][0]["answer"] == "ستة أشهر [1]."


def test_other_users_cannot_see_or_use_a_conversation(app_env, monkeypatch):
    client, login, _ = app_env
    monkeypatch.setattr(ask_module, "answer_question", fake_answer)
    cid = ask(client, login("gulf_employee"), "سؤال").json()["conversation_id"]
    other = login("gulf_admin")          # same company, higher role: still not theirs
    assert client.get("/conversations", headers=other).json() == []
    assert client.get(f"/conversations/{cid}", headers=other).status_code == 404
    assert client.delete(f"/conversations/{cid}", headers=other).status_code == 404
    assert ask(client, other, "سؤال", cid).status_code == 404
    assert client.post("/ask/stream", json={"question": "سؤال", "conversation_id": cid}, headers=other).status_code == 404


def test_rename_and_delete(app_env, monkeypatch):
    client, login, _ = app_env
    monkeypatch.setattr(ask_module, "answer_question", fake_answer)
    h = login("nile_employee")
    cid = ask(client, h, "سؤال").json()["conversation_id"]
    assert client.patch(f"/conversations/{cid}", json={"title": "الإجازات"}, headers=h).json()["title"] == "الإجازات"
    assert client.delete(f"/conversations/{cid}", headers=h).status_code == 204
    assert client.get("/conversations", headers=h).json() == []
    assert client.get(f"/conversations/{cid}", headers=h).status_code == 404


def test_failed_answer_saves_nothing(app_env, monkeypatch):
    client, login, _ = app_env

    def boom(question, scope=None, on_delta=None):
        raise RuntimeError("All Gemini models failed.")
    monkeypatch.setattr(ask_module, "answer_question", boom)
    h = login("gulf_employee")
    assert ask(client, h, "سؤال").status_code == 503
    assert client.get("/conversations", headers=h).json() == []
