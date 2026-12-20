import os
from dotenv import load_dotenv

from app.integrations.image_providers.gemini_provider import (
    GeminiImageProvider,
)
from app.integrations.image_providers.comfyui_provider import (
    ComfyUIImageProvider,
)
from app.integrations.image_providers.cloudflare_provider import (
    CloudflareImageProvider,
)

load_dotenv()


def get_image_provider():

    provider_name = os.getenv(
        "IMAGE_PROVIDER", "cloudflare"
    ).strip().lower()

    providers = {
        "gemini": GeminiImageProvider,
        "comfyui": ComfyUIImageProvider,
        "cloudflare": CloudflareImageProvider,
    }

    provider_class = providers.get(provider_name)

    if provider_class is None:
        raise ValueError(
            f"Unsupported image provider: {provider_name}"
        )

    return provider_class()