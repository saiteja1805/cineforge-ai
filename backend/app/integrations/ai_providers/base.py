"""Provider-neutral interfaces for text-generation models."""
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class ModelConfig:
    task: str
    provider: str
    model: str
    api_key: str
    base_url: str | None = None


@dataclass(frozen=True)
class GenerationResult:
    text: str
    provider: str
    model: str
    usage: dict[str, Any] | None = None


class LLMProvider(Protocol):
    def generate_json(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        config: ModelConfig,
        generation_options: dict[str, Any] | None = None,
    ) -> GenerationResult:
        """Generate JSON matching a supplied JSON schema."""
        ...
