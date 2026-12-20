
import base64
import os
from pathlib import Path

import httpx

from app.integrations.image_providers.base import (
    ImageProvider,
    GeneratedImage,
)


class CloudflareImageProvider(ImageProvider):

    def __init__(self):
        self.account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID")
        self.api_token = os.getenv("CLOUDFLARE_API_TOKEN")

        self.model = os.getenv(
            "CLOUDFLARE_IMAGE_MODEL",
            "@cf/black-forest-labs/flux-1-schnell",
        )

        self.timeout = int(
            os.getenv("IMAGE_TIMEOUT_SECONDS", "180")
        )

        if not self.account_id:
            raise RuntimeError(
                "CLOUDFLARE_ACCOUNT_ID is missing."
            )

        if not self.api_token:
            raise RuntimeError(
                "CLOUDFLARE_API_TOKEN is missing."
            )

        self.url = (
            "https://api.cloudflare.com/client/v4/accounts/"
            f"{self.account_id}/ai/run/{self.model}"
        )

    def generate(
        self,
        prompt: str,
        output_path: Path,
        aspect_ratio: str = "3:2",
    ) -> GeneratedImage:

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        payload = {
            "prompt": prompt,
            "steps": 8,
        }

        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }

        try:
            with httpx.Client(
                timeout=self.timeout
            ) as client:

                response = client.post(
                    self.url,
                    headers=headers,
                    json=payload,
                )

                response.raise_for_status()

                content_type = response.headers.get(
                    "content-type", ""
                ).lower()

                if "application/json" in content_type:
                    result = response.json()

                    if "result" not in result:
                        raise RuntimeError(
                            f"Unexpected Cloudflare response: "
                            f"{result}"
                        )

                    image_base64 = result["result"].get("image")

                    if not image_base64:
                        raise RuntimeError(
                            "Cloudflare response contains no image."
                        )

                    image_bytes = base64.b64decode(
                        image_base64,
                        validate=True,
                    )

                    mime_type = "image/jpeg"

                elif content_type.startswith("image/"):
                    image_bytes = response.content
                    mime_type = content_type.split(";")[0]

                else:
                    raise RuntimeError(
                        "Unexpected response content type: "
                        f"{content_type}"
                    )

                if not image_bytes:
                    raise RuntimeError(
                        "Cloudflare returned an empty image."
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
                f"Cloudflare API error "
                f"{exc.response.status_code}: {detail}"
            ) from exc

        except httpx.RequestError as exc:
            raise RuntimeError(
                f"Cloudflare connection failed: {exc}"
            ) from exc
