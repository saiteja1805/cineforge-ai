"""Adapter for OpenAI-compatible chat-completions APIs (Groq, OpenRouter, Mistral, etc.)."""
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.integrations.ai_providers.base import GenerationResult, ModelConfig


class OpenAICompatibleProvider:
    def generate_json(
        self,
        *,
        prompt: str,
        schema: dict[str, Any],
        config: ModelConfig,
        generation_options: dict[str, Any] | None = None,
    ) -> GenerationResult:
        if not config.base_url:
            raise RuntimeError(f"No base URL configured for provider '{config.provider}'.")
        payload: dict[str, Any] = {
            "model": config.model,
            "messages": [
                {"role": "system", "content": "Return only valid JSON matching the requested schema. Do not include markdown."},
                {"role": "user", "content": prompt + "\\n\\nJSON schema:\\n" + json.dumps(schema, ensure_ascii=False)},
            ],
            "response_format": {"type": "json_object"},
        }
        payload.update(generation_options or {})
        request = Request(
            config.base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {config.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/saiteja1805/cineforge-ai",
                "X-Title": "CineForge AI",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=180) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1500]
            raise RuntimeError(f"{config.provider} API returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError(f"{config.provider} request failed: {exc}") from exc

        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"{config.provider} returned an unexpected chat-completions response.") from exc
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError(f"{config.provider}/{config.model} returned empty content.")
        return GenerationResult(
            text=content,
            provider=config.provider,
            model=config.model,
            usage=body.get("usage"),
        )
