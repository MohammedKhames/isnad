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
