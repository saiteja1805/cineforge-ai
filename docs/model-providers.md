# Model provider configuration

CineForge uses task-specific model selection. Application services call provider-neutral generation interfaces; provider SDKs and HTTP APIs are isolated in adapters.

## Environment variables

Set a provider and model independently for each task:

```dotenv
AI_DEFAULT_PROVIDER=gemini

SCREENPLAY_PROVIDER=gemini
SCREENPLAY_MODEL=gemini-3.8-flash

DIRECTOR_PROVIDER=groq
DIRECTOR_MODEL=openai/gpt-oss-120b

GEMINI_API_KEY=
GROQ_API_KEY=
OPENAI_API_KEY=
OPENROUTER_API_KEY=
MISTRAL_API_KEY=
```

Task-specific `*_PROVIDER` values take precedence over `AI_DEFAULT_PROVIDER`. Task-specific `*_MODEL` values take precedence over provider-level `*_MODEL` values. Provider credentials use `{PROVIDER}_API_KEY`.

## Supported text providers

- `gemini`: Google GenAI SDK and schema-constrained JSON output.
- `openai`, `groq`, `openrouter`, `mistral`: OpenAI-compatible Chat Completions adapter.
- `custom`: any compatible endpoint, configured with `CUSTOM_API_KEY` and `CUSTOM_BASE_URL`.

For a custom compatible endpoint, select `custom` for the task and set the task's model name, for example `DIRECTOR_PROVIDER=custom` and `DIRECTOR_MODEL=provider-model-id`.

## Adding a provider

1. Implement the `LLMProvider.generate_json` contract from `ai_providers/base.py`.
2. Return a `GenerationResult` containing text, provider, model and optional usage.
3. Register the adapter in `ai_providers/registry.py`.
4. Add configuration and adapter tests.

Provider output is still parsed and validated against CineForge's Pydantic schemas. Director plans must additionally pass the existing continuity validator. Provider fallback is deliberately not automatic yet: switching providers should be an explicit configuration decision until compatibility and quality are benchmarked.

## Current scope

This abstraction currently covers screenplay generation and Director shot planning (text/JSON generation). Image, video, speech and audio providers require their own task-specific interfaces and adapters; they are not silently routed through this LLM interface.
