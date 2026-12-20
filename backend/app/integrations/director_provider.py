import json
import os
import random
import time
import logging
import re

from dotenv import load_dotenv
from google import genai
from google.genai import errors

from app.schemas.director import DirectorPlan
from app.services.director_validator import validate_director_plan

load_dotenv()
logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3


class DirectorProviderError(Exception):
    pass


def generate_director_plan(project: dict, screenplay: dict) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise DirectorProviderError("GEMINI_API_KEY is not configured; deterministic fallback is required.")
    model_name = os.getenv("GEMINI_MODEL", "gemini-helium").strip()
    thinking_level = os.getenv("GEMINI_THINKING_LEVEL", "high").strip().lower()
    allowed_thinking_levels = {"minimal", "low", "medium", "high", "xhigh"}
    if thinking_level not in allowed_thinking_levels:
        raise DirectorProviderError(
            f"Invalid GEMINI_THINKING_LEVEL: {thinking_level}. "
            f"Choose one of: {', '.join(sorted(allowed_thinking_levels))}."
        )

    logger.info(
        "Director model selected: %s (thinking_level=%s)",
        model_name,
        thinking_level,
    )
    client = genai.Client(api_key=api_key)
    prompt = f"""
You are a supervising animation film director and shot designer. Return a complete JSON shot plan matching the supplied schema.
PROJECT: {json.dumps(project, ensure_ascii=False)}
SCREENPLAY AND CHARACTER BIBLE: {json.dumps(screenplay, ensure_ascii=False)}

DIRECTOR REQUIREMENTS:
- Cover the film duration exactly once with contiguous, non-overlapping shots in screenplay scene order.
- Cover every scene's complete time window; do not omit, reorder, or cross scene boundaries.
- Use dynamic shot counts and durations based on dramatic beats, action, pauses and dialogue. Each shot is 1–10 seconds. Do not divide scenes mechanically into equal-duration shots. Preserve the existing 16-shot structure when dramatically coherent, but adjust boundaries when required for natural pacing. Times are absolute film seconds; segment times are local to their shot.
- VISUAL STYLE: cinematic anime + dimensional 3D hybrid: expressive anime facial design and hand-painted anime sensibility, dimensional 3D environments, coherent perspective, volumetric lighting, depth and filmic camera movement. Avoid switching between flat 2D and photorealistic live action.
- Every image_prompt is a complete standalone still-frame prompt. Every video_prompt is a complete standalone motion prompt. Never append overrides to a conflicting scene prompt.
- Maintain character appearance, wardrobe, props, geography, lighting, eyelines, screen direction and state continuity across adjacent shots. Repeat concise character identity and wardrobe anchors in every standalone prompt where visible.
- Track persistent prop states explicitly. A receiver is distinct from its cord: a character may hold the handset while a severed cord remains detached and untouched.
- For every transformation, identify the current stage (beginning / progressing / completed) and show a materially different stage from the preceding shot. A character actively dissolving must remain in visible_character_ids while any part is visible.
- visible_character_ids includes only people visibly in frame. An off-screen phone speaker is not visible unless physically shown in the shot.
- Use normalized character IDs: lowercase names with non-alphanumeric runs replaced by hyphens (e.g. Neil becomes neil).
- Keep dialogue speaker identity separate from visual presence. A character speaking over a telephone may be off-screen and must not be added to visible_character_ids.
- Preserve physical prop state exactly. If an object is established as unplugged, severed, broken, closed or otherwise changed, do not silently restore or contradict that state in later shots. Describe the prop's state and position in every shot where it matters.
- Every timed segment needs a stable unique line_id across the entire film. Allocate every original dialogue line exactly once, preserving exact speaker and wording. Keep each original line intact and assign it to one shot long enough to accommodate it; never clip, split, repeat or invent dialogue. Validation must fail if it cannot fit.
- Allocate each non-empty scene narration exactly once, preserving its exact text. Never repeat narration across shots.
- Distinguish an active transformation from a completed transformed environment, and show a visible progression across consecutive shots rather than repeating the same state.
- TWO-CHARACTER BLOCKING (mandatory): Whenever Neil and Tara are both visible, the composition field itself must explicitly name each character and state their distinct screen position (left/right/center), depth plane (foreground/midground/background), approximate physical separation in metres or an unambiguous near/far relationship, relative apparent scale, and eyeline target. Do not rely on image_prompt or video_prompt to supply missing blocking. Example format: "Neil is in the left foreground, larger in frame; Tara is in the right midground approximately 4 metres away and appears smaller; Neil looks screen-right toward Tara, Tara looks screen-left toward Neil." Adapt positions to the screenplay and camera angle; do not copy the example mechanically. For Shot 9, establish the geography of both characters clearly. For Shot 13, keep Neil and Tara spatially distinct while Tara dissolves; describe Neil's position and Tara's remaining visible position and scale. For character reaction shots, do not accidentally retain a previous wide composition.
- REAR-VIEW LOCK (mandatory): When a shot is specified as rear-view, from behind, or back-facing, the character's head, shoulders and torso remain oriented away from camera for the entire shot, including the final frame. Never say the character turns, rotates, looks back, looks over a shoulder toward, or faces the camera. Camera movement may travel forward behind the character toward the view they are watching, but must not cross the rear camera axis. For Shot 15, Neil stays back-facing while the camera glides from behind him toward the sunrise; express this consistently in character_actions, camera_movement, composition, image_prompt and video_prompt.
- SEVERED-CORD LOCK (mandatory): The telephone cord was severed/disconnected and remains detached in every later scene. It may rest beside the phone or hang detached from the base, but it must never become connected, be held, clutched, gripped, picked up or manipulated. Neil may hold the receiver/handset only; explicitly distinguish the handset from the detached cord whenever both are relevant. Preserve this state in Shot 15 and every other shot mentioning the cord.
- Every shot needs a distinct dramatic purpose, framing, camera angle/movement, explicit composition, action, continuity_in and continuity_out.
- Do not invent props, dialogue, narration or contradictory camera instructions.
- Sound and music are scene-scoped; do not duplicate them as independent shot events.
Return JSON only.
"""
    last_error = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = client.interactions.create(
                model=model_name,
                input=prompt,
                generation_config={"thinking_level": thinking_level},
                response_format={"type": "text", "mime_type": "application/json", "schema": DirectorPlan.model_json_schema()},
            )
            if not response or not response.output_text:
                raise DirectorProviderError("Gemini returned an empty director plan.")
            plan = DirectorPlan.model_validate_json(response.output_text).model_dump()
            issues = validate_director_plan(plan, screenplay, int(project["duration_seconds"]))
            if issues:
                last_error = DirectorProviderError("Director plan validation failed: " + " | ".join(issues[:12]))
                if attempt < MAX_ATTEMPTS - 1:
                    shot_specific = []
                    for issue in issues:
                        match = re.search(r"Shot (\d+)", issue)
                        if not match:
                            continue
                        shot_no = match.group(1)
                        if "severed/disconnected cord state" in issue or "confuses the disconnected cord" in issue or "reconnects the established" in issue:
                            shot_specific.append(
                                f"SHOT {shot_no} CORD REPAIR: In every relevant shot field, explicitly state that the telephone cord is severed, detached and unplugged. It rests separately and untouched. Neil may hold the handset/receiver only. Remove any description of clutching, holding, glowing, reconnecting, plugging in, pulling or manipulating the cord."
                            )
                        if "explicit two-character positions and relative scale/distance" in issue:
                            shot_specific.append(
                                f"SHOT {shot_no} BLOCKING REPAIR: Rewrite the composition field itself with named, distinct screen positions and depth planes for Neil and Tara, their approximate separation, relative apparent scale, and BOTH eyelines with directions and targets. Adapt the staging to this shot."
                            )
                        if "rear-view camera constraint" in issue:
                            shot_specific.append(
                                f"SHOT {shot_no} REAR-VIEW REPAIR: Remove every affirmative instruction for Neil to turn, rotate, look back, look over his shoulder or face camera. Keep his head, shoulders and torso facing away for the entire shot. The camera alone glides forward behind him toward the sunrise. Make action, camera_angle, camera_movement, composition, image_prompt and video_prompt mutually consistent."
                            )
                    prompt += (
                        "\n\nREVISION REQUIRED — VALIDATOR FEEDBACK. Return the complete corrected JSON plan, not a patch. "
                        "Fix every listed issue in its relevant structured fields. Preserve screenplay facts, exact dialogue and narration, timing coverage, character identity and shot order. "
                        "For every shot in which the severed telephone cord is visible or relevant, explicitly preserve its detached, unplugged and untouched state; never make the cord glow, move, reconnect or be handled. The handset is a separate object. "
                        "For any two-character shot, put named screen positions, depth planes, separation, relative scale and both eyeline directions directly in composition. "
                        "For rear-view shots, keep the character back-facing throughout; only the camera may move forward behind the character. "
                        + " ".join(shot_specific)
                        + " VALIDATOR ISSUES: " + " | ".join(issues[:12])
                    )
                    continue
                break
            return plan
        except errors.APIError as exc:
            last_error = exc
            if exc.code not in {408, 429, 500, 502, 503, 504} or attempt == MAX_ATTEMPTS - 1:
                break
            delay = 2 ** (attempt + 1) + random.uniform(0, 1)
            logger.warning("Gemini director API error %s; retrying in %.2fs.", exc.code, delay)
            time.sleep(delay)
        except Exception as exc:
            last_error = exc
            if attempt < MAX_ATTEMPTS - 1:
                prompt += "\n\nThe previous response could not be parsed or validated. Return a corrected complete JSON plan matching the schema exactly. Error: " + str(exc)[:1200]
                continue
            break
    raise DirectorProviderError(f"AI director failed: {last_error}") from last_error
