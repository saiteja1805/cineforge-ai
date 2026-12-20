import json
import re
from datetime import datetime, timezone

from app.database import get_connection
from app.services.screenplay_service import retrieve_screenplay


MIN_SHOT_SECONDS = 3
MAX_SHOT_SECONDS = 8

SHOT_VARIANTS = [
    {
        "name": "establishing composition",
        "image": "Compose as an establishing frame: show the environment and the character's position clearly.",
        "video": "Begin with restrained environmental motion and a readable establishing composition.",
    },
    {
        "name": "character reaction",
        "image": "Compose as an intimate reaction frame: prioritise the character's face, gaze and readable emotion.",
        "video": "Emphasise subtle facial acting, eye movement and natural breathing; keep the camera intimate.",
    },
    {
        "name": "detail insert",
        "image": "Compose as a cinematic detail insert focused on the important prop, gesture or environmental clue.",
        "video": "Use precise small-scale motion on the focal detail; avoid unrelated movement.",
    },
    {
        "name": "emotional close-up",
        "image": "Compose as an emotional close-up with expressive eyes and controlled cinematic depth of field.",
        "video": "Use restrained micro-expressions and a slow controlled camera move.",
    },
]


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


def _characters_in_scene(scene: dict, characters: list[dict]) -> list[str]:
    """Find named characters in scene descriptions, actions, prompts and dialogue."""
    fields = [
        scene.get("location", ""),
        scene.get("visual_description", ""),
        scene.get("character_actions", ""),
        scene.get("narration", ""),
        scene.get("image_prompt", ""),
        scene.get("video_prompt", ""),
        scene.get("continuity_notes", ""),
    ]
    for line in scene.get("dialogues") or []:
        fields.extend([line.get("speaker", ""), line.get("text", "")])
    haystack = " ".join(str(value) for value in fields).casefold()

    found = []
    for character in characters:
        name = character.get("name", "").strip()
        if not name:
            continue
        pattern = r"(?<![\w])" + re.escape(name.casefold()) + r"(?![\w])"
        if re.search(pattern, haystack):
            found.append(_character_slug(name))
    return list(dict.fromkeys(found))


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
        character_ids = _characters_in_scene(scene, characters)

        for shot_index, shot_duration in enumerate(durations, start=1):
            variant = SHOT_VARIANTS[(shot_index - 1) % len(SHOT_VARIANTS)]
            base_image_prompt = scene.get("image_prompt", "")
            base_video_prompt = scene.get("video_prompt", "")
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
                "character_ids": character_ids,
                "shot_framing": variant["name"],
                "narration": scene.get("narration", ""),
                "dialogues": scene.get("dialogues") or [],
                "image_prompt": " ".join(part for part in [base_image_prompt, variant["image"]] if part),
                "video_prompt": " ".join(part for part in [base_video_prompt, variant["video"]] if part),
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
