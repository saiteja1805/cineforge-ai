import json
import re
from datetime import datetime, timezone

from app.database import get_connection
from app.services.screenplay_service import retrieve_screenplay


MIN_SHOT_SECONDS = 3
MAX_SHOT_SECONDS = 8

# Shot directions are selected from the actual scene content and source camera
# language. They change composition and motion, not merely append a generic label.
_PROP_TERMS = (
    "phone", "telephone", "receiver", "handset", "letter", "photograph",
    "photo", "mug", "key", "door", "window", "ring", "cord", "microphone",
)
_REAR_VIEW_TERMS = ("from behind", "rear view", "back view", "over the shoulder")
_CLOSE_VIEW_TERMS = ("close-up", "close up", "portrait", "profile", "face")
_WIDE_VIEW_TERMS = ("wide", "establishing", "landscape", "environment")


def _split_duration(total_seconds: int) -> list[int]:
    """Split a scene into shots of at most eight seconds, preserving its duration."""
    if total_seconds <= 0:
        raise ValueError("Scene duration must be a positive number of seconds.")
    if total_seconds < MIN_SHOT_SECONDS:
        return [total_seconds]
    count = max(1, (total_seconds + MAX_SHOT_SECONDS - 1) // MAX_SHOT_SECONDS)
    while count > 1 and total_seconds // count < MIN_SHOT_SECONDS:
        count -= 1
    base, remainder = divmod(total_seconds, count)
    return [base + (1 if index < remainder else 0) for index in range(count)]


def _character_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")


def _find_character_ids(text: str, characters: list[dict]) -> list[str]:
    haystack = str(text or "").casefold()
    found = []
    for character in characters:
        name = str(character.get("name", "")).strip()
        if not name:
            continue
        pattern = r"(?<![\w])" + re.escape(name.casefold()) + r"(?![\w])"
        if re.search(pattern, haystack):
            slug = _character_slug(name)
            if slug:
                found.append(slug)
    return list(dict.fromkeys(found))


def _character_presence(scene: dict, characters: list[dict]) -> dict:
    """Separate on-screen characters, dialogue speakers and textual references."""
    visible_text = " ".join(str(scene.get(key, "") or "") for key in (
        "visual_description", "character_actions", "image_prompt"
    ))
    speaking_text = " ".join(
        str(line.get("speaker", "") or "")
        for line in (scene.get("dialogues") or [])
    )
    all_text = " ".join(str(scene.get(key, "") or "") for key in (
        "location", "visual_description", "character_actions", "narration",
        "image_prompt", "video_prompt", "continuity_notes"
    ))
    all_text += " " + " ".join(
        str(line.get("speaker", "") or "") + " " + str(line.get("text", "") or "")
        for line in (scene.get("dialogues") or [])
    )
    visible = _find_character_ids(visible_text, characters)
    speaking = _find_character_ids(speaking_text, characters)
    referenced = _find_character_ids(all_text, characters)
    return {
        "visible_character_ids": visible,
        "speaking_character_ids": speaking,
        "referenced_character_ids": referenced,
        # Backwards-compatible field: characters visibly present OR speaking.
        "character_ids": list(dict.fromkeys(visible + speaking)),
    }


def _shot_direction(scene: dict, shot_index: int, shot_count: int) -> dict:
    """Derive a coherent shot composition from source visuals and camera language."""
    visual = str(scene.get("visual_description", "") or "")
    actions = str(scene.get("character_actions", "") or "")
    angle = str(scene.get("camera_angle", "") or "")
    movement = str(scene.get("camera_movement", "") or "")
    combined = " ".join((visual, actions, angle)).casefold()
    angle_lower = angle.casefold()

    has_prop = any(term in combined for term in _PROP_TERMS)
    rear_view = any(term in angle_lower for term in _REAR_VIEW_TERMS)
    close_view = any(term in angle_lower for term in _CLOSE_VIEW_TERMS)
    wide_view = any(term in angle_lower for term in _WIDE_VIEW_TERMS)

    if shot_index == 1 and (wide_view or not close_view):
        framing = "scene-establishing composition"
        image = (
            "SHOT COMPOSITION: Use a vertical wide-to-medium establishing frame. "
            "Preserve the specified location and show the spatial relationship between "
            "the visible character(s) and important environment. Keep faces recognizable "
            "but do not crop this into a portrait."
        )
        video = (
            "SHOT ACTION: Open on the environment, then execute the specified camera "
            "movement toward the scene's main subject. Keep background motion subtle "
            "and preserve the established geography."
        )
    elif rear_view:
        framing = "rear-view environmental composition"
        image = (
            "SHOT COMPOSITION: Retain the explicitly specified rear view. Show the "
            "character from behind with their gaze and body orientation leading into "
            "the environment; do not invent a frontal facial close-up."
        )
        video = (
            "SHOT ACTION: Preserve the rear-facing orientation. Use restrained body "
            "movement and let environmental motion support the character's moment; "
            "do not turn the character toward camera unless scripted."
        )
    elif has_prop and shot_index > 1:
        framing = "story-prop detail insert"
        image = (
            "SHOT COMPOSITION: Create a deliberate detail insert of the story-relevant "
            "prop or gesture already present in the scene. Make its defining state and "
            "relationship to the character unmistakable; do not add a new prop."
        )
        video = (
            "SHOT ACTION: Animate only the relevant small-scale action on the existing "
            "prop or hand gesture, with a controlled focus change. Preserve prop position "
            "and state from the preceding shot."
        )
    elif close_view or shot_index > 1:
        framing = "character performance close-up"
        image = (
            "SHOT COMPOSITION: Frame the visible character in a medium close-up or "
            "close-up, prioritising the scripted gaze and emotion. Maintain the exact "
            "hair, face and wardrobe; avoid showing a character who is not on screen."
        )
        video = (
            "SHOT ACTION: Focus on the scripted performance through restrained eye "
            "movement, blinking, breathing and only the emotion stated in the scene. "
            "Keep the camera movement subtle and motivated."
        )
    else:
        framing = "action-focused medium composition"
        image = (
            "SHOT COMPOSITION: Use a medium composition that clearly reads the "
            "scripted physical action and its immediate spatial context."
        )
        video = (
            "SHOT ACTION: Show the action as a single readable movement, maintaining "
            "body position, screen direction and continuity with the previous shot."
        )

    if shot_count > 1:
        image += (
            f" This is shot {shot_index} of {shot_count} within the same scene; "
            "compose it as a distinct edit point, not a duplicate of the preceding frame."
        )
        video += (
            f" This is shot {shot_index} of {shot_count}; create a visibly different "
            "camera composition while maintaining continuous action and screen direction."
        )

    return {"name": framing, "image": image, "video": video}


def build_shot_breakdown(project: dict, screenplay: dict) -> dict:
    scenes = screenplay.get("scenes") or []
    if not scenes:
        raise ValueError("The screenplay contains no scenes.")

    expected_duration = int(project["duration_seconds"])
    screenplay_duration = sum(int(scene["duration_seconds"]) for scene in scenes)
    if screenplay_duration != expected_duration:
        raise ValueError(
            f"Screenplay duration ({screenplay_duration}s) does not match "
            f"project duration ({expected_duration}s). Regenerate or correct the screenplay."
        )

    characters = screenplay.get("characters", [])
    shots = []
    timeline_cursor = 0

    for scene_index, scene in enumerate(scenes, start=1):
        scene_duration = int(scene["duration_seconds"])
        durations = _split_duration(scene_duration)
        scene_cursor = timeline_cursor
        presence = _character_presence(scene, characters)

        for shot_index, shot_duration in enumerate(durations, start=1):
            direction = _shot_direction(scene, shot_index, len(durations))
            base_image_prompt = str(scene.get("image_prompt", "") or "").strip()
            base_video_prompt = str(scene.get("video_prompt", "") or "").strip()
            shots.append({
                "shot_number": len(shots) + 1,
                "scene_number": scene.get("scene_number", scene_index),
                "shot_in_scene": shot_index,
                "title": f"{scene.get('title', f'Scene {scene_index}')} — Shot {shot_index}",
                "start_seconds": scene_cursor,
                "end_seconds": scene_cursor + shot_duration,
                "duration_seconds": shot_duration,
                "location": scene.get("location", ""),
                "time_of_day": scene.get("time_of_day", ""),
                "visual_description": scene.get("visual_description", ""),
                "character_actions": scene.get("character_actions", ""),
                "camera_angle": scene.get("camera_angle", ""),
                "camera_movement": scene.get("camera_movement", ""),
                "lighting": scene.get("lighting", ""),
                **presence,
                "shot_framing": direction["name"],
                "narration": scene.get("narration", ""),
                "dialogues": scene.get("dialogues") or [],
                "image_prompt": " ".join(
                    part for part in (base_image_prompt, direction["image"]) if part
                ),
                "video_prompt": " ".join(
                    part for part in (base_video_prompt, direction["video"]) if part
                ),
                "sound_effects": scene.get("sound_effects", []),
                "music_direction": scene.get("music_direction", ""),
                "continuity_notes": scene.get("continuity_notes", ""),
            })
            scene_cursor += shot_duration

        timeline_cursor += scene_duration

    if timeline_cursor != expected_duration:
        raise ValueError("Generated shot timeline does not match project duration.")

    return {
        "project_id": project["id"],
        "project_title": project["title"],
        "total_duration_seconds": expected_duration,
        "scene_count": len(scenes),
        "shot_count": len(shots),
        "shots": shots,
        "status": "planned",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def create_shot_breakdown(project: dict) -> dict:
    record = retrieve_screenplay(project["id"])
    if not record:
        raise ValueError("Generate a screenplay before creating a shot breakdown.")
    breakdown = build_shot_breakdown(project, record["screenplay"])
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO shot_breakdowns (project_id, breakdown_json, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
                breakdown_json = excluded.breakdown_json,
                created_at = excluded.created_at
            """,
            (project["id"], json.dumps(breakdown), breakdown["created_at"]),
        )
    return breakdown


def retrieve_shot_breakdown(project_id: str):
    with get_connection() as connection:
        row = connection.execute(
            "SELECT breakdown_json FROM shot_breakdowns WHERE project_id = ?",
            (project_id,),
        ).fetchone()
    return json.loads(row["breakdown_json"]) if row else None
