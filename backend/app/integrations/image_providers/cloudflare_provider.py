import base64
import os
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image

from app.integrations.image_providers.base import (
    ImageProvider,
    GeneratedImage,
)


class CloudflareImageProvider(ImageProvider):
    """Cloudflare Workers AI image provider with optional image references."""

    REFERENCE_MODEL = "@cf/black-forest-labs/flux-2-klein-9b"
    supports_reference_images = True

    def __init__(self):
        self.account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID")
        self.api_token = os.getenv("CLOUDFLARE_API_TOKEN")
        self.model = os.getenv(
            "CLOUDFLARE_IMAGE_MODEL",
            "@cf/black-forest-labs/flux-1-schnell",
        )
        self.timeout = int(os.getenv("IMAGE_TIMEOUT_SECONDS", "180"))

        if not self.account_id:
            raise RuntimeError("CLOUDFLARE_ACCOUNT_ID is missing.")
        if not self.api_token:
            raise RuntimeError("CLOUDFLARE_API_TOKEN is missing.")

        self.url = (
            "https://api.cloudflare.com/client/v4/accounts/"
            f"{self.account_id}/ai/run/{self.model}"
        )

    @staticmethod
    def _prepare_reference(path: Path) -> bytes:
        if not path.is_file():
            raise FileNotFoundError(f"Reference image not found: {path}")

        with Image.open(path) as source:
            image = source.convert("RGB")
            image.thumbnail((511, 511), Image.Resampling.LANCZOS)
            buffer = BytesIO()
            image.save(buffer, format="JPEG", quality=90, optimize=True)
            return buffer.getvalue()

    @staticmethod
    def _extract_image(response: httpx.Response):
        content_type = response.headers.get("content-type", "").lower()

        if "application/json" in content_type:
            payload = response.json()
            image_base64 = payload.get("result", {}).get("image")
            if not image_base64:
                raise RuntimeError(
                    f"Cloudflare response did not contain an image: {payload}"
                )
            return base64.b64decode(image_base64, validate=True)

        if content_type.startswith("image/"):
            return response.content

        raise RuntimeError(f"Unexpected Cloudflare content type: {content_type}")

    def generate(
        self,
        prompt: str,
        output_path: Path,
        aspect_ratio: str = "3:2",
        reference_images: list[Path] | None = None,
    ) -> GeneratedImage:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        reference_images = reference_images or []

        if len(reference_images) > 4:
            raise ValueError("Cloudflare FLUX.2 accepts at most four references.")

        if reference_images and self.model != self.REFERENCE_MODEL:
            raise RuntimeError(
                "Reference images require CLOUDFLARE_IMAGE_MODEL="
                f"{self.REFERENCE_MODEL}. The configured model "
                f"{self.model!r} is text-to-image only."
            )

        width, height = (1024, 682)
        if aspect_ratio == "16:9":
            width, height = 1024, 576
        elif aspect_ratio == "9:16":
            width, height = 576, 1024
        elif aspect_ratio == "1:1":
            width, height = 1024, 1024

        headers = {"Authorization": f"Bearer {self.api_token}"}

        try:
            with httpx.Client(timeout=self.timeout) as client:
                if reference_images:
                    data = {
                        "prompt": prompt,
                        "width": str(width),
                        "height": str(height),
                    }
                    files = {}
                    for index, reference_path in enumerate(reference_images):
                        files[f"input_image_{index}"] = (
                            f"reference_{index}.jpg",
                            self._prepare_reference(Path(reference_path)),
                            "image/jpeg",
                        )
                    response = client.post(
                        self.url, headers=headers, data=data, files=files
                    )
                else:
                    # Preserve the existing JSON request for FLUX.1 schnell.
                    response = client.post(
                        self.url,
                        headers={**headers, "Content-Type": "application/json"},
                        json={"prompt": prompt, "steps": 8},
                    )

                response.raise_for_status()
                image_bytes = self._extract_image(response)

            if not image_bytes:
                raise RuntimeError("Cloudflare returned an empty image.")

            # Verify actual image bytes and report the real format.
            with Image.open(BytesIO(image_bytes)) as generated:
                image_format = (generated.format or "").upper()
                generated.verify()

            mime_by_format = {
                "PNG": "image/png",
                "JPEG": "image/jpeg",
                "WEBP": "image/webp",
            }
            mime_type = mime_by_format.get(image_format)
            if mime_type is None:
                raise RuntimeError(
                    f"Unsupported image format returned by Cloudflare: {image_format}"
                )

            output_path.write_bytes(image_bytes)
            return GeneratedImage(
                file_path=str(output_path),
                provider="cloudflare",
                mime_type=mime_type,
            )

        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:1500]
            raise RuntimeError(
                f"Cloudflare API error {exc.response.status_code}: {detail}"
            ) from exc
        except httpx.RequestError as exc:
            raise RuntimeError(f"Cloudflare connection failed: {exc}") from exc
