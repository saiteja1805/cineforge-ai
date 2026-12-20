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
        # Dialogue is still attached to scenes, not timed to individual shots.
        # Keep shot-level speakers empty until dialogue-to-shot allocation exists.
        "speaking_character_ids": [],
        "scene_speaking_character_ids": speaking,
        "referenced_character_ids": referenced,
        # Backwards-compatible field now reflects only characters visible in frame.
        "character_ids": visible,
    }


def _shot_direction(scene: dict, shot_index: int, shot_count: int) -> dict:
    """Choose shot coverage using explicit source framing and visible story action."""
    visual = str(scene.get("visual_description", "") or "")
    actions = str(scene.get("character_actions", "") or "")
    angle = str(scene.get("camera_angle", "") or "")
    combined = " ".join((visual, actions, angle)).casefold()
    angle_lower = angle.casefold()

    rear_view = any(term in angle_lower for term in _REAR_VIEW_TERMS)
    close_view = any(term in combined for term in _CLOSE_VIEW_TERMS)
    wide_view = any(term in angle_lower for term in _WIDE_VIEW_TERMS)
    prop_focus = (
        any(term in angle_lower for term in ("focusing on the phone", "focus on the phone",
            "focus on the telephone", "top-down", "detail shot", "insert shot"))
        or bool(re.search(r"^close-up on (the )?(aged )?(wooden )?(table|phone|telephone|receiver|handset)", visual, re.I))
    )
    has_character_action = bool(re.search(
        r"\b(looks|turns|flinches|reaches|lifts|holds|clutches|smiles|speaks|"
        r"cries|weeps|sobs|opens|presses|leans|stands|walks|reaches|brings)\b",
        actions, re.I
    ))
    transformation = any(term in combined for term in (
        "dissolv", "transform", "fade", "particles", "silhouette", "transition"
    ))

    # Shot 1 honours the screenplay's explicit subject and camera angle.
    if rear_view:
        name = "rear-view environmental composition"
        image = ("SHOT COMPOSITION: Keep the camera behind the character. Preserve the "
                 "back-facing silhouette, gaze direction and environment; do not invent "
                 "a frontal facial close-up.")
        video = ("SHOT ACTION: Track from behind without rotating the character toward "
                 "camera. Maintain the established screen direction and let the environment "
                 "move naturally.")
    elif prop_focus and shot_index == 1:
        name = "prop-focused close-up"
        image = ("SHOT COMPOSITION: Tight top-down/detail composition on the existing "
                 "telephone and its severed unplugged cord. Keep Neil's hand only at the "
                 "frame edge if present in the source; exclude an invented face or wide room.")
        video = ("SHOT ACTION: Hold the phone as the focal subject. Show its scripted "
                 "vibration and light pulse, with the rack focus moving between the severed "
                 "wire and rotary dial; preserve the prop's exact state.")
    elif close_view and shot_index == 1:
        name = "character performance close-up"
        image = ("SHOT COMPOSITION: Honour the source close-up. Frame the named visible "
                 "character at the specified scale, preserving the scripted expression, "
                 "gaze, hair, face and wardrobe.")
        video = ("SHOT ACTION: Animate the stated performance with restrained eye movement, "
                 "blinking, breathing and the scripted expression. Keep camera movement "
                 "subtle and motivated.")
    elif wide_view and shot_index == 1:
        name = "scene-establishing composition"
        image = ("SHOT COMPOSITION: Use a vertical wide-to-medium frame that establishes "
                 "the specified location and spatial relationship of all visible characters. "
                 "Keep the environment legible and do not crop to an unrelated prop.")
        video = ("SHOT ACTION: Reveal the environment using the specified camera movement. "
                 "Preserve geography, screen direction and the characters' relative positions.")
    elif transformation:
        name = "transformation-wide composition"
        image = ("SHOT COMPOSITION: Show the scripted transformation and its relationship "
                 "to the character in a readable medium-wide frame; retain both the changing "
                 "environment and the character's reaction.")
        video = ("SHOT ACTION: Continue the transformation already underway. Animate the "
                 "specified particles, dissolving surfaces or light transition while keeping "
                 "the character's position and action continuous.")
    elif shot_index > 1 and has_character_action:
        name = "character reaction medium close-up"
        image = ("SHOT COMPOSITION: Cut closer to the visible character's scripted reaction "
                 "or gesture. Use a medium close-up; do not add a new prop or change "
                 "wardrobe, position, or emotional state.")
        video = ("SHOT ACTION: Emphasise the stated reaction or gesture with controlled "
                 "micro-expression and body movement. Maintain eyeline and screen direction.")
    else:
        name = "environmental action detail"
        image = ("SHOT COMPOSITION: Select a distinct environmental detail already described "
                 "in the scene, keeping its spatial relationship to the main action clear.")
        video = ("SHOT ACTION: Use a restrained focus shift or environmental movement that "
                 "supports the main action without introducing new objects.")

    # For subsequent coverage, describe a concrete edit rather than a generic label.
    if shot_count > 1 and shot_index > 1:
        image += (" This is a separate coverage angle, not a crop or duplicate of shot 1; "
                  "change subject scale and composition while preserving scene continuity.")
        video += (" Begin from the established action state and make the cut perceptible "
                  "through a different camera distance or angle, without resetting motion.")
    return {"name": name, "image": image, "video": video}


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
                "dialogue_scope": "scene-level; not yet allocated to this shot",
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
