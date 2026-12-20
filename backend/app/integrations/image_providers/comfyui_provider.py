import json
import os
import time
from pathlib import Path
from urllib.parse import urljoin

import httpx

from app.integrations.image_providers.base import (
    ImageProvider,
    GeneratedImage,
)


class ComfyUIImageProvider(ImageProvider):

    def __init__(self):
        self.base_url = os.getenv(
            "COMFYUI_BASE_URL",
            "http://127.0.0.1:8188",
        ).rstrip("/")

        self.workflow_path = Path(
            os.getenv(
                "COMFYUI_WORKFLOW_PATH",
                "workflows/character_reference_api.json",
            )
        )

        self.timeout = int(
            os.getenv("IMAGE_TIMEOUT_SECONDS", "180")
        )

        self.poll_interval = float(
            os.getenv("COMFYUI_POLL_INTERVAL", "2")
        )

    def _replace_placeholders(self, value, prompt, aspect_ratio):
        if isinstance(value, dict):
            return {
                key: self._replace_placeholders(
                    item, prompt, aspect_ratio
                )
                for key, item in value.items()
            }

        if isinstance(value, list):
            return [
                self._replace_placeholders(
                    item, prompt, aspect_ratio
                )
                for item in value
            ]

        if value == "__PROMPT__":
            return prompt

        if value == "__ASPECT_RATIO__":
            return aspect_ratio

        return value

    def generate(
        self,
        prompt: str,
        output_path: Path,
        aspect_ratio: str = "3:2",
    ) -> GeneratedImage:

        if not self.workflow_path.exists():
            raise FileNotFoundError(
                f"ComfyUI workflow not found: {self.workflow_path}"
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)

        workflow = json.loads(
            self.workflow_path.read_text(encoding="utf-8")
        )

        workflow = self._replace_placeholders(
            workflow, prompt, aspect_ratio
        )

        with httpx.Client(timeout=30) as client:

            # Submit workflow
            submit_response = client.post(
                f"{self.base_url}/prompt",
                json={"prompt": workflow},
            )
            submit_response.raise_for_status()

            prompt_id = submit_response.json()["prompt_id"]

            # Wait for completion
            deadline = time.monotonic() + self.timeout
            history = None

            while time.monotonic() < deadline:

                history_response = client.get(
                    f"{self.base_url}/history/{prompt_id}"
                )
                history_response.raise_for_status()

                history_data = history_response.json()
                history = history_data.get(prompt_id)

                if history and history.get("outputs"):
                    break

                time.sleep(self.poll_interval)

            else:
                raise TimeoutError(
                    f"ComfyUI job timed out: {prompt_id}"
                )

            # Find first generated image
            for node_output in history["outputs"].values():

                images = node_output.get("images", [])

                if not images:
                    continue

                image_info = images[0]

                image_response = client.get(
                    f"{self.base_url}/view",
                    params={
                        "filename": image_info["filename"],
                        "subfolder": image_info.get("subfolder", ""),
                        "type": image_info.get("type", "output"),
                    },
                )
                image_response.raise_for_status()

                output_path.write_bytes(image_response.content)

                mime_type = image_response.headers.get(
                    "content-type", "image/png"
                )

                return GeneratedImage(
                    file_path=str(output_path),
                    provider="comfyui",
                    mime_type=mime_type,
                )

        raise RuntimeError(
            f"ComfyUI completed without producing an image: {prompt_id}"
        )