"""Google Gemini adapter implementing the common JSON-generation contract."""
from typing import Any

from google import genai

from app.integrations.ai_providers.base import GenerationResult, ModelConfig


class GeminiProvider:
    def generate_json(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        config: ModelConfig,
        generation_options: dict[str, Any] | None = None,
    ) -> GenerationResult:
        client = genai.Client(api_key=config.api_key)
        options = dict(generation_options or {})
        request = {
            "model": config.model,
            "input": prompt,
            "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
        }
        if options:
            request["generation_config"] = options
        response = client.interactions.create(**request)

        # Prefer the Interactions response text field, with compatibility for
        # SDK versions that expose the output_text convenience property.
        output = getattr(response, "text", None) or getattr(response, "output_text", None)
        if not isinstance(output, str) or not output.strip():
            raise RuntimeError(f"{config.provider}/{config.model} returned an empty response.")
        return GenerationResult(text=output, provider=config.provider, model=config.model)
