import json
from datetime import datetime, timezone

from app.database import get_connection
from app.services.screenplay_service import retrieve_screenplay


MIN_SHOT_SECONDS = 3
MAX_SHOT_SECONDS = 8


def _split_duration(total_seconds: int) -> list[int]:
    """Split a scene into shots of 3–8 seconds while preserving exact duration."""
    if total_seconds < MIN_SHOT_SECONDS:
        return [total_seconds]
    count = max(1, (total_seconds + MAX_SHOT_SECONDS - 1) // MAX_SHOT_SECONDS)
    while count > 1 and total_seconds // count < MIN_SHOT_SECONDS:
        count -= 1
    base, remainder = divmod(total_seconds, count)
    return [base + (1 if index < remainder else 0) for index in range(count)]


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

    character_lookup = {
        character["name"].strip().casefold(): character
        for character in screenplay.get("characters", [])
    }
    shots = []
    timeline_cursor = 0

    for scene_index, scene in enumerate(scenes, start=1):
        scene_duration = int(scene["duration_seconds"])
        if scene_duration <= 0:
            raise ValueError(f"Scene {scene_index} has an invalid duration.")

        durations = _split_duration(scene_duration)
        scene_start = timeline_cursor
        scene_cursor = scene_start
        dialogue = scene.get("dialogues") or []
        speaker_names = list(dict.fromkeys(
            line.get("speaker", "").strip()
            for line in dialogue if line.get("speaker", "").strip()
        ))
        known_characters = [
            character_lookup[name.casefold()]
            for name in speaker_names if name.casefold() in character_lookup
        ]
        character_ids = [
            "-".join(
                part for part in "".join(
                    ch.lower() if ch.isalnum() else "-" for ch in character["name"]
                ).split("-") if part
            )
            for character in known_characters
        ]

        for shot_index, shot_duration in enumerate(durations, start=1):
            shot_number = len(shots) + 1
            shots.append({
                "shot_number": shot_number,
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
                "narration": scene.get("narration", ""),
                "dialogues": dialogue,
                "image_prompt": scene.get("image_prompt", ""),
                "video_prompt": scene.get("video_prompt", ""),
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
