"""The fallback logic, tested with a fake Gemini client (no network)."""
import pytest
from google.genai import errors

import app.generation.answerer as answerer


class FakeModels:
    def __init__(self, failing: dict[str, int]):
        self.failing, self.calls = failing, []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        if model in self.failing:
            raise errors.APIError(self.failing[model], {"error": {"message": "x", "status": "X"}})
        return type("R", (), {"text": f"answer from {model} [1]"})()


def use_fake(monkeypatch, failing):
    fake = type("C", (), {"models": FakeModels(failing)})()
    monkeypatch.setattr(answerer, "_gemini", lambda: fake)
    monkeypatch.setattr(answerer, "get_settings", lambda: type("S", (), {"gemini_models": ["main", "backup"]})())
    return fake.models


def test_uses_main_model_when_healthy(monkeypatch):
    use_fake(monkeypatch, failing={})
    assert answerer.generate("q", []) == ("answer from main [1]", "main")


def test_falls_back_when_main_is_overloaded(monkeypatch):
    models = use_fake(monkeypatch, failing={"main": 503})
    assert answerer.generate("q", [])[1] == "backup"
    assert models.calls == ["main", "backup"]


def test_does_not_hide_real_errors(monkeypatch):
    models = use_fake(monkeypatch, failing={"main": 403})   # bad API key: must NOT fall back
    with pytest.raises(errors.APIError):
        answerer.generate("q", [])
    assert models.calls == ["main"]


def test_falls_back_on_timeout_504(monkeypatch):
    """Found on 7 Dec 2026: an overloaded model hit our 30 s deadline and returned 504."""
    models = use_fake(monkeypatch, failing={"main": 504})
    assert answerer.generate("q", [])[1] == "backup"
    assert models.calls == ["main", "backup"]


class FakeStreamModels:
    """generate_content_stream: yields pieces; can fail before or after the first piece."""
    def __init__(self, fail_before=(), fail_after=()):
        self.fail_before, self.fail_after, self.calls = set(fail_before), set(fail_after), []

    def generate_content_stream(self, model, contents, config):
        self.calls.append(model)
        if model in self.fail_before:
            raise errors.APIError(503, {"error": {"message": "x", "status": "X"}})
        yield type("R", (), {"text": f"{model}: part1 "})()
        if model in self.fail_after:
            raise errors.APIError(503, {"error": {"message": "x", "status": "X"}})
        yield type("R", (), {"text": "part2 [1]"})()


def use_stream_fake(monkeypatch, **kw):
    fake = type("C", (), {"models": FakeStreamModels(**kw)})()
    monkeypatch.setattr(answerer, "_gemini", lambda: fake)
    monkeypatch.setattr(answerer, "get_settings", lambda: type("S", (), {"gemini_models": ["main", "backup"]})())
    return fake.models


def test_streaming_passes_every_piece(monkeypatch):
    use_stream_fake(monkeypatch)
    pieces = []
    assert answerer.generate("q", [], on_delta=pieces.append) == ("main: part1 part2 [1]", "main")
    assert pieces == ["main: part1 ", "part2 [1]"]


def test_streaming_falls_back_before_first_piece(monkeypatch):
    models = use_stream_fake(monkeypatch, fail_before={"main"})
    pieces = []
    assert answerer.generate("q", [], on_delta=pieces.append)[1] == "backup"
    assert models.calls == ["main", "backup"] and pieces[0].startswith("backup")


def test_streaming_does_not_mix_two_models_in_one_answer(monkeypatch):
    # main already sent text, then failed: switching to backup would glue two answers together
    models = use_stream_fake(monkeypatch, fail_after={"main"})
    with pytest.raises(RuntimeError, match="mid-answer"):
        answerer.generate("q", [], on_delta=lambda t: None)
    assert models.calls == ["main"]


class TimeoutStreamModels(FakeStreamModels):
    def __init__(self, exc):
        super().__init__()
        self.exc = exc

    def generate_content_stream(self, model, contents, config):
        self.calls.append(model)
        if model == "main":
            raise self.exc
        yield type("R", (), {"text": "backup answer [1]"})()


@pytest.mark.parametrize("exc_name", ["httpx", "httpx2", "builtin"])
def test_streaming_falls_back_on_client_timeout(monkeypatch, exc_name):
    """Found on 9 Dec 2026: httpx2.ReadTimeout slipped past the fallback ("Internal error")."""
    if exc_name == "httpx2":
        httpx2 = pytest.importorskip("httpx2")
        exc = httpx2.ReadTimeout("The read operation timed out")
    elif exc_name == "httpx":
        import httpx
        exc = httpx.ReadTimeout("The read operation timed out")
    else:
        exc = TimeoutError("The read operation timed out")
    fake = type("C", (), {"models": TimeoutStreamModels(exc)})()
    monkeypatch.setattr(answerer, "_gemini", lambda: fake)
    monkeypatch.setattr(answerer, "get_settings", lambda: type("S", (), {"gemini_models": ["main", "backup"]})())
    assert answerer.generate("q", [], on_delta=lambda t: None) == ("backup answer [1]", "backup")
    assert fake.models.calls == ["main", "backup"]
