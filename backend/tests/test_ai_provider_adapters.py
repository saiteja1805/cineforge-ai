import json
from types import SimpleNamespace

from app.integrations.ai_providers.base import ModelConfig
from app.integrations.ai_providers.gemini import GeminiProvider
from app.integrations.ai_providers.openai_compatible import OpenAICompatibleProvider


def test_gemini_adapter_reads_interactions_text(monkeypatch):
    captured = {}

    class FakeInteractions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(text='{"ok": true}')

    class FakeClient:
        def __init__(self, api_key):
            assert api_key == "test-key"
            self.interactions = FakeInteractions()

    monkeypatch.setattr("app.integrations.ai_providers.gemini.genai.Client", FakeClient)
    config = ModelConfig(task="screenplay", provider="gemini", model="test-model", api_key="test-key")

    result = GeminiProvider().generate_json(
        prompt="Write JSON",
        schema={"type": "object"},
        config=config,
    )

    assert result.text == '{"ok": true}'
    assert captured["model"] == "test-model"
    assert captured["response_format"]["mime_type"] == "application/json"


def test_openai_compatible_adapter_sends_schema_with_real_newlines(monkeypatch):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "choices": [{"message": {"content": '{"ok": true}'}}],
                "usage": {"total_tokens": 12},
            }).encode("utf-8")

    def fake_urlopen(request, timeout):
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("app.integrations.ai_providers.openai_compatible.urlopen", fake_urlopen)
    config = ModelConfig(
        task="director",
        provider="groq",
        model="test-model",
        api_key="test-key",
        base_url="https://example.test/v1",
    )

    result = OpenAICompatibleProvider().generate_json(
        prompt="Create a plan",
        schema={"type": "object"},
        config=config,
    )

    user_content = captured["body"]["messages"][1]["content"]
    assert "\n\nJSON schema:\n" in user_content
    assert result.text == '{"ok": true}'
    assert result.usage == {"total_tokens": 12}
    assert captured["timeout"] == 180
