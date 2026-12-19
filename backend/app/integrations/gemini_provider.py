
import os
import time
import random
import logging

from dotenv import load_dotenv
from google import genai
from google.genai import errors

from app.schemas.screenplay import Screenplay

load_dotenv()

logger = logging.getLogger(__name__)

MODEL_NAME = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.8-flash"
)

MAX_ATTEMPTS = 3


class GeminiProviderError(Exception):
    pass


def create_interaction_with_retry(client, prompt):

    for attempt in range(MAX_ATTEMPTS):

        try:
            return client.interactions.create(
                model=MODEL_NAME,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": Screenplay.model_json_schema()
                }
            )

        except errors.APIError as exc:

            retryable_codes = {
                408, 429, 500, 502, 503, 504
            }

            if exc.code not in retryable_codes:
                raise

            if attempt == MAX_ATTEMPTS - 1:
                raise

            delay = (
                2 ** (attempt + 1)
                + random.uniform(0, 1)
            )

            logger.warning(
                "Gemini API error %s. Retry %s/%s in %.2f seconds.",
                exc.code,
                attempt + 1,
                MAX_ATTEMPTS - 1,
                delay
            )

            time.sleep(delay)


def generate_screenplay(project: dict) -> Screenplay:

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise GeminiProviderError(
            "GEMINI_API_KEY is not configured."
        )

    client = genai.Client(api_key=api_key)

    scene_count = min(
        12,
        max(6, round(project["duration_seconds"] / 15))
    )

    prompt = f"""
You are a professional anime film screenwriter,
cinematic director and animation production designer.

Create an original, emotionally compelling screenplay
and detailed animation production plan.

PROJECT INFORMATION:

Title: {project["title"]}
Story idea: {project["story_idea"]}
Duration: {project["duration_seconds"]} seconds
Aspect ratio: {project["aspect_ratio"]}
Animation style: {project["animation_style"]}

CREATIVE REQUIREMENTS:

1. Create a complete story with a meaningful beginning,
   development, climax and resolution.

2. Create exactly {scene_count} scenes.

3. The sum of all scene durations MUST equal exactly
   {project["duration_seconds"]} seconds.

4. Every scene must advance the story.

5. Create memorable characters with distinctive,
   consistent visual appearances.

6. Character descriptions must remain consistent
   across every scene.

7. Write natural, emotionally engaging narration.

8. Include dialogue wherever it improves storytelling.

9. Use cinematic shot composition, meaningful camera
   movements, lighting and visual storytelling.

10. Every scene must contain a detailed image prompt
    and a separate image-to-video motion prompt.

11. Include appropriate environmental sound effects
    and background music directions.

12. Avoid generic filler, repetitive narration and
    unnecessary scenes.

13. Ensure the ending delivers a memorable emotional
    impact.

14. Use natural Indian English narration unless
    another language is explicitly requested.

15. Keep visual direction consistent throughout.

Return the screenplay using the supplied JSON schema.
Do not include markdown or commentary outside the schema.
"""

    try:

        interaction = create_interaction_with_retry(
            client,
            prompt
        )

        if not interaction or not interaction.output_text:
            raise GeminiProviderError(
                "The model returned an empty response."
            )

        screenplay = Screenplay.model_validate_json(
            interaction.output_text
        )

        if len(screenplay.scenes) != scene_count:
            raise GeminiProviderError(
                f"Expected {scene_count} scenes, "
                f"received {len(screenplay.scenes)}."
            )

        if any(
            scene.duration_seconds <= 0
            for scene in screenplay.scenes
        ):
            raise GeminiProviderError(
                "Scene durations must be positive."
            )

        actual_duration = sum(
            scene.duration_seconds
            for scene in screenplay.scenes
        )

        if actual_duration != project["duration_seconds"]:
            raise GeminiProviderError(
                "Generated scene durations do not match "
                "the requested project duration."
            )

        return screenplay

    except GeminiProviderError:
        raise

    except Exception as exc:
        raise GeminiProviderError(
            f"Screenplay generation failed: {exc}"
        ) from exc
