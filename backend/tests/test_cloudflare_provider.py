from io import BytesIO

from PIL import Image

from app.integrations.image_providers.cloudflare_provider import (
    CloudflareImageProvider,
)


def _png_bytes():
    buffer = BytesIO()
    Image.new("RGB", (8, 8), "navy").save(buffer, format="PNG")
    return buffer.getvalue()


class FakeResponse:
    headers = {"content-type": "image/png"}

    def __init__(self, content=None):
        self.content = content or _png_bytes()

    def raise_for_status(self):
        return None


class FakeClient:
    def __init__(self, *args, **kwargs):
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        LAST_CALL["url"] = url
        LAST_CALL["kwargs"] = kwargs
        return FakeResponse()


LAST_CALL = {}


def _provider(monkeypatch, model):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "test-account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "test-token")
    monkeypatch.setenv("CLOUDFLARE_IMAGE_MODEL", model)
    monkeypatch.setattr(
        "app.integrations.image_providers.cloudflare_provider.httpx.Client",
        FakeClient,
    )
    LAST_CALL.clear()
    return CloudflareImageProvider()


def test_flux2_klein_sends_reference_as_multipart(tmp_path, monkeypatch):
    provider = _provider(
        monkeypatch, "@cf/black-forest-labs/flux-2-klein-9b"
    )
    reference = tmp_path / "reference.png"
    Image.new("RGB", (1200, 800), "orange").save(reference)
    output = tmp_path / "result.tmp"

    result = provider.generate(
        prompt="Keep the same character identity.",
        output_path=output,
        reference_images=[reference],
    )

    kwargs = LAST_CALL["kwargs"]
    assert "data" in kwargs
    assert kwargs["data"]["prompt"] == "Keep the same character identity."
    assert "input_image_0" in kwargs["files"]
    assert "json" not in kwargs
    assert result.mime_type == "image/png"
    assert output.read_bytes().startswith(b"\x89PNG")


def test_flux2_klein_uses_multipart_even_without_reference(tmp_path, monkeypatch):
    provider = _provider(
        monkeypatch, "@cf/black-forest-labs/flux-2-klein-9b"
    )

    provider.generate(
        prompt="Create Tara from her character description.",
        output_path=tmp_path / "tara.tmp",
    )

    kwargs = LAST_CALL["kwargs"]
    assert kwargs["data"]["prompt"].startswith("Create Tara")
    assert kwargs.get("files") is None
    assert "json" not in kwargs


def test_flux1_schnell_keeps_existing_json_request(tmp_path, monkeypatch):
    provider = _provider(
        monkeypatch, "@cf/black-forest-labs/flux-1-schnell"
    )

    provider.generate(
        prompt="A cinematic anime character sheet.",
        output_path=tmp_path / "result.tmp",
    )

    kwargs = LAST_CALL["kwargs"]
    assert kwargs["json"] == {
        "prompt": "A cinematic anime character sheet.",
        "steps": 8,
    }
    assert "data" not in kwargs
    assert "files" not in kwargs


def test_reference_is_resized_below_512_pixels(tmp_path):
    reference = tmp_path / "large.png"
    Image.new("RGB", (2048, 1024), "white").save(reference)

    prepared = CloudflareImageProvider._prepare_reference(reference)
    image = Image.open(BytesIO(prepared))

    assert image.width < 512
    assert image.height < 512
