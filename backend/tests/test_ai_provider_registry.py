import pytest

from app.integrations.ai_providers.registry import (
    ModelConfigurationError,
    get_model_config,
    get_provider,
)


def test_task_specific_provider_configuration(monkeypatch):
    monkeypatch.setenv("SCREENPLAY_PROVIDER", "groq")
    monkeypatch.setenv("SCREENPLAY_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    config = get_model_config("screenplay")

    assert config.provider == "groq"
    assert config.model == "openai/gpt-oss-120b"
    assert config.api_key == "test-key"
    assert config.base_url == "https://api.groq.com/openai/v1"


def test_provider_can_be_selected_by_default(monkeypatch):
    monkeypatch.delenv("SCREENPLAY_PROVIDER", raising=False)
    monkeypatch.setenv("AI_DEFAULT_PROVIDER", "openrouter")
    monkeypatch.setenv("SCREENPLAY_MODEL", "some/free-model")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    provider, config = get_provider("screenplay")

    assert config.provider == "openrouter"
    assert provider.__class__.__name__ == "OpenAICompatibleProvider"


def test_missing_api_key_has_actionable_error(monkeypatch):
    monkeypatch.setenv("DIRECTOR_PROVIDER", "groq")
    monkeypatch.setenv("DIRECTOR_MODEL", "some-model")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(ModelConfigurationError, match="GROQ_API_KEY"):
        get_model_config("director")


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("SCREENPLAY_PROVIDER", "unknown-provider")

    with pytest.raises(ModelConfigurationError, match="Unsupported SCREENPLAY_PROVIDER"):
        get_model_config("screenplay")
