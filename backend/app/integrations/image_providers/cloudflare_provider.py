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
    """Cloudflare Workers AI image provider.

    FLUX.2 Klein accepts up to four reference images using multipart fields
    named input_image_0 through input_image_3. Reference images are resized
    to remain below the model's 512x512 input limit.
    """

    REFERENCE_MODEL = "@cf/black-forest-labs/flux-2-klein-9b"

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

        data = {
            "prompt": prompt,
            "width": str(width),
            "height": str(height),
        }
        files = {}
        opened_files = []

        try:
            for index, reference_path in enumerate(reference_images):
                image_bytes = self._prepare_reference(Path(reference_path))
                files[f"input_image_{index}"] = (
                    f"reference_{index}.jpg",
                    image_bytes,
                    "image/jpeg",
                )

            headers = {"Authorization": f"Bearer {self.api_token}"}
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    self.url,
                    headers=headers,
                    data=data,
                    files=files or None,
                )
                response.raise_for_status()

            content_type = response.headers.get("content-type", "").lower()
            if "application/json" in content_type:
                payload = response.json()
                image_base64 = payload.get("result", {}).get("image")
                if not image_base64:
                    raise RuntimeError(
                        f"Cloudflare response did not contain an image: {payload}"
                    )
                image_bytes = base64.b64decode(image_base64, validate=True)
                mime_type = "image/png"
            elif content_type.startswith("image/"):
                image_bytes = response.content
                mime_type = content_type.split(";")[0]
            else:
                raise RuntimeError(
                    f"Unexpected Cloudflare content type: {content_type}"
                )

            if not image_bytes:
                raise RuntimeError("Cloudflare returned an empty image.")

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
