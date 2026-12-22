"""Tests for incident_agent.config."""

from incident_agent.config import Settings


def test_defaults_load_without_api_key(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)
    assert settings.GEMINI_API_KEY is None
    assert settings.IA_LLM == "gemini"
    assert settings.IA_MODEL == "gemini-3.8-flash"
    assert settings.IA_MAX_ITERATIONS == 5
    assert settings.IA_MAX_TOOL_CALLS == 25


def test_environment_overrides(monkeypatch):
    monkeypatch.setenv("IA_LLM", "mock")
    monkeypatch.setenv("IA_MAX_ITERATIONS", "7")
    monkeypatch.setenv("GEMINI_API_KEY", "sk-test-123")
    settings = Settings()
    assert settings.IA_LLM == "mock"
    assert settings.IA_MAX_ITERATIONS == 7
    assert settings.GEMINI_API_KEY.get_secret_value() == "sk-test-123"


def test_secret_not_shown_when_printed(capsys):
    settings = Settings(GEMINI_API_KEY="sk-secret-value")
    print(settings)
    captured = capsys.readouterr()
    assert "sk-secret-value" not in captured.out
