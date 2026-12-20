import os
import time
from pathlib import Path

from google import genai
from google.genai import types

from app.integrations.image_providers.base import (
    ImageProvider,
    GeneratedImage,
)


class GeminiImageProvider(ImageProvider):

    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is missing from .env")

        self.model = os.getenv(
            "GEMINI_IMAGE_MODEL",
            "gemini-3.1-flash-lite-image",
        )

        self.retries = int(os.getenv("IMAGE_RETRY_ATTEMPTS", "3"))
        self.client = genai.Client(api_key=api_key)

    def generate(
        self,
        prompt: str,
        output_path: Path,
        aspect_ratio: str = "3:2",
    ) -> GeneratedImage:

        output_path.parent.mkdir(parents=True, exist_ok=True)

        last_error = None

        for attempt in range(self.retries):
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_modalities=["IMAGE"],
                        image_config=types.ImageConfig(
                            aspect_ratio=aspect_ratio,
                        ),
                    ),
                )

                for part in response.parts:
                    if part.inline_data:
                        generated_image = part.as_image()
                        generated_image.save(str(output_path))

                        return GeneratedImage(
                            file_path=str(output_path),
                            provider="gemini",
                            mime_type=(
                                part.inline_data.mime_type
                                or "image/png"
                            ),
                        )

                raise RuntimeError(
                    "Gemini returned no image in its response."
                )

            except Exception as exc:
                last_error = exc

                error_text = str(exc).upper()

                # Do not retry permanent quota or access failures.
                if (
                    "RESOURCE_EXHAUSTED" in error_text
                    or "429" in error_text
                    or "PERMISSION_DENIED" in error_text
                    or "403" in error_text
                ):
                    raise RuntimeError(
                        f"Gemini quota/access issue: {exc}"
                    ) from exc

                if attempt < self.retries - 1:
                    time.sleep(2 ** attempt)

        raise RuntimeError(
            f"Gemini image generation failed: {last_error}"
        )