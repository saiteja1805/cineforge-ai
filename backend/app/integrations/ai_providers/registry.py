"""Configuration and provider registry for task-specific model selection."""
import os

from dotenv import load_dotenv

from app.integrations.ai_providers.base import ModelConfig
from app.integrations.ai_providers.gemini import GeminiProvider
from app.integrations.ai_providers.openai_compatible import OpenAICompatibleProvider

load_dotenv()

_PROVIDERS = {
    "gemini": GeminiProvider,
    "openai": OpenAICompatibleProvider,
    "groq": OpenAICompatibleProvider,
    "openrouter": OpenAICompatibleProvider,
    "mistral": OpenAICompatibleProvider,
    "custom": OpenAICompatibleProvider,
}

_DEFAULT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "mistral": "https://api.mistral.ai/v1",
}


class ModelConfigurationError(RuntimeError):
    pass


def get_model_config(task: str) -> ModelConfig:
    """Resolve task-specific settings, falling back to AI_DEFAULT_PROVIDER."""
    task_key = task.strip().upper()
    provider = os.getenv(f"{task_key}_PROVIDER", os.getenv("AI_DEFAULT_PROVIDER", "gemini")).strip().lower()
    if provider not in _PROVIDERS:
        raise ModelConfigurationError(
            f"Unsupported {task_key}_PROVIDER '{provider}'. Registered providers: {', '.join(sorted(_PROVIDERS))}."
        )

    provider_key = provider.upper()
    api_key = os.getenv(f"{provider_key}_API_KEY", "").strip()
    model = os.getenv(f"{task_key}_MODEL", os.getenv(f"{provider_key}_MODEL", "")).strip()
    if provider == "gemini":
        api_key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
        model = model or os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
    base_url = os.getenv(f"{provider_key}_BASE_URL", "").strip() or _DEFAULT_BASE_URLS.get(provider)

    if not api_key:
        raise ModelConfigurationError(f"{provider_key}_API_KEY is not configured for task '{task_key}'.")
    if not model:
        raise ModelConfigurationError(f"No model configured for task '{task_key}'. Set {task_key}_MODEL or {provider_key}_MODEL.")

    return ModelConfig(task=task_key.lower(), provider=provider, model=model, api_key=api_key, base_url=base_url)


def get_provider(task: str):
    config = get_model_config(task)
    return _PROVIDERS[config.provider](), config


def get_model_label(task: str) -> str:
    config = get_model_config(task)
    return f"{config.provider}/{config.model}"
