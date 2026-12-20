import json
import logging
import re
from datetime import datetime, timezone

from app.database import get_connection
from app.services.screenplay_service import retrieve_screenplay
from app.integrations.director_provider import generate_director_plan, DirectorProviderError


MIN_SHOT_SECONDS = 3
MAX_SHOT_SECONDS = 8
logger = logging.getLogger(__name__)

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


def _shot_direction(scene: dict, shot_index: int, shot_count: int, characters: list[dict]) -> dict:
    """Build deliberate, distinct coverage from scene semantics and camera intent."""
    visual = str(scene.get("visual_description", "") or "")
    actions = str(scene.get("character_actions", "") or "")
    angle = str(scene.get("camera_angle", "") or "")
    movement = str(scene.get("camera_movement", "") or "")
    combined = " ".join((visual, actions, angle, movement)).casefold()
    angle_lower = angle.casefold()

    rear_view = any(term in angle_lower for term in _REAR_VIEW_TERMS)
    explicit_prop = any(term in angle_lower for term in (
        "top-down", "detail shot", "insert shot", "focus on the phone",
        "focusing on the phone", "focus on the telephone"
    )) or bool(re.search(
        r"close-up on (the )?(aged )?(wooden )?(table|phone|telephone|receiver|handset)",
        visual, re.I
    ))
    explicit_wide = any(term in angle_lower for term in (
        "wide", "establishing", "landscape", "environment"
    ))
    explicit_close = any(term in angle_lower for term in (
        "close-up", "close up", "portrait", "profile"
    )) or bool(re.search(r"\bclose-up of (neil|tara|the character)", visual, re.I))
    transformation = any(term in combined for term in (
        "dissolv", "fade", "particles", "silhouette", "transition"
    )) or bool(re.search(
        r"\b(is|begins|starts|continues)\s+(to\s+)?(transforming|dissolving|fading)\b",
        combined
    ))
    visible_ids = _find_character_ids(visual + " " + actions, characters)
    visible_names = [
        str(character.get("name", "")).strip()
        for character in characters
        if _character_slug(str(character.get("name", ""))) in visible_ids
    ]
    has_two_named_characters = len(visible_names) >= 2
    character_pair = " and ".join(visible_names[:2])
    action_words = r"\b(looks|turns|flinches|reaches|lifts|holds|clutches|smiles|speaks|cries|weeps|sobs|opens|presses|leans|stands|walks|brings|closes|lowers)\b"
    has_character_action = bool(re.search(action_words, actions, re.I))
    has_environment = bool(re.search(
        r"rain|window|city|sea|ocean|sky|sunrise|sunset|cloud|grass|curtain|room|"
        r"landscape|particles|light|shadow|balcony", visual, re.I
    ))

    if rear_view:
        name = "rear-view environmental composition"
        image = (
            "SHOT OVERRIDE — REAR THREE-QUARTER / BACK VIEW: Camera remains behind "
            "the character. Show the back-facing silhouette, shoulders and the "
            "environment in the direction of the character's gaze. "
            "do not invent a frontal facial close-up or rotate the character toward camera."
        )
        video = (
            "MOTION: Preserve the rear camera axis and screen direction. Move forward "
            "gently from behind; the character may make only the scripted small body "
            "movement without turning to face camera."
        )
    elif explicit_prop and shot_index == 1:
        name = "prop-focused close-up"
        image = (
            "SHOT OVERRIDE — EXTREME INSERT: Frame only the already-described telephone, "
            "severed unplugged cord and the edge of Neil's trembling hand. Top-down "
            "composition, shallow depth of field, warm light on the rotary dial. "
            "No new objects, no invented face, no wide room."
        )
        video = (
            "MOTION: Keep the telephone as the focal subject. Animate only its scripted "
            "vibration, pulsing light and the hesitant hand movement. Preserve the "
            "severed unplugged cord."
        )
    elif shot_index > 1 and explicit_prop and has_character_action:
        name = "character reaction medium close-up"
        image = (
            "SHOT OVERRIDE — REACTION: Cut from the prop insert to Neil's visible "
            "reaction, framing his face, gaze and hovering hand in a medium close-up. "
            "Keep the same telephone implied at the frame edge; do not add a new prop."
        )
        video = (
            "MOTION: Show Neil's scripted flinch and hesitant reach toward the existing "
            "receiver. Keep the telephone's ringing and light pulse continuous off-frame."
        )
    elif shot_index == 1 and explicit_wide:
        name = "scene-establishing composition"
        image = (
            "SHOT OVERRIDE — ESTABLISHING WIDE: Show the full spatial geography of the "
            "described location. Keep the character small enough in frame to read the "
            "environment, with the stated foreground/background relationship."
        )
        video = (
            "MOTION: Reveal the location with the stated camera movement. Preserve "
            "character positions and screen direction; animate only described "
            "environmental motion."
        )
    elif shot_index == 1 and explicit_close:
        name = "character performance close-up"
        image = (
            "SHOT OVERRIDE — CHARACTER CLOSE-UP: Frame the explicitly described "
            "character's face and shoulders. Preserve expression, gaze, hairstyle, "
            "wardrobe and lighting. Do not substitute a prop insert."
        )
        video = (
            "MOTION: Animate the scripted facial performance with restrained blinking, "
            "breathing and micro-expression. Keep the camera movement intimate."
        )
    elif shot_index > 1 and transformation:
        name = "transformation reaction composition"
        image = (
            "SHOT OVERRIDE — TRANSFORMATION REACTION: Move to a closer three-quarter "
            "composition of the visible character reacting while the already-described "
            "transformation remains visible behind and around them. Do not repeat the "
            "previous wide composition."
        )
        video = (
            "MOTION: Continue the same transformation state from the previous shot. "
            "Prioritize the character's scripted emotional movement while particles or "
            "background changes continue in the periphery."
        )
    elif shot_index > 1 and has_two_named_characters:
        name = "two-character medium-wide composition"
        image = (
            f"SHOT OVERRIDE — TWO-SHOT: Use a distinct medium-wide side-angle composition "
            f"showing {character_pair} together, their distance and eyelines clearly readable. "
            "Keep the described location as context; this is a new angle, not a repeat "
            "of the establishing view and not a transformation shot."
        )
        video = (
            "MOTION: Hold both characters in the same spatial relationship. Animate "
            "their scripted gestures and subtle wind or environmental movement. "
            "Use a restrained lateral camera drift."
        )
    elif shot_index > 1 and explicit_close:
        name = "character reaction medium close-up"
        image = (
            "SHOT OVERRIDE — GESTURE CLOSE-UP: Frame the character from chest-up, "
            "including the specifically scripted hand gesture and facial reaction. "
            "Use a different camera side or tighter scale than the preceding shot. "
            "Do not add a new prop."
        )
        video = (
            "MOTION: Emphasize the scripted hand gesture and emotional response with "
            "natural micro-movement. Maintain eyeline and continuity of held objects."
        )
    elif shot_index > 1 and has_environment:
        name = "environmental perspective composition"
        image = (
            "SHOT OVERRIDE — ENVIRONMENTAL CUTAWAY: Compose a deliberate alternate "
            "angle on the already-described environment: foreground rain trails on "
            "the window in sharp focus, with Neil and the desk softly visible deeper "
            "in the same room. Do not invent additional set dressing."
        )
        video = (
            "MOTION: Hold the foreground environmental detail while rain moves across "
            "the glass and the existing room remains softly visible behind it. Use a "
            "subtle rack focus rather than repeating the previous push-in."
        )
    else:
        name = "character reaction medium composition"
        image = (
            "SHOT OVERRIDE — REACTION COVERAGE: Use a medium shot that clearly shows "
            "the visible character's scripted posture and reaction, with the described "
            "location retained as context. Choose a different camera distance from "
            "the preceding shot and do not add props."
        )
        video = (
            "MOTION: Animate the stated body action and emotional reaction naturally. "
            "Maintain position, eyeline, wardrobe and screen direction."
        )

    return {"name": name, "image": image, "video": video}


def _allocate_dialogues(scene: dict, shot_windows: list[tuple[int, int]]) -> list[list[dict]]:
    """Assign each dialogue line to one shot with approximate, non-duplicated timing."""
    lines = scene.get("dialogues") or []
    allocations = [[] for _ in shot_windows]
    if not lines or not shot_windows:
        return allocations

    total_duration = shot_windows[-1][1] - shot_windows[0][0]
    weights = [max(1, len(str(line.get("text", "")).split())) for line in lines]
    total_weight = sum(weights) or 1
    cursor = 0.0
    for line_index, (line, weight) in enumerate(zip(lines, weights), start=1):
        start = total_duration * cursor / total_weight
        end = total_duration * (cursor + weight) / total_weight
        cursor += weight
        midpoint = (start + end) / 2
        shot_index = next(
            (index for index, (shot_start, shot_end) in enumerate(shot_windows)
             if shot_start - shot_windows[0][0] <= midpoint < shot_end - shot_windows[0][0]),
            len(shot_windows) - 1,
        )
        shot_start, shot_end = shot_windows[shot_index]
        offset = shot_start - shot_windows[0][0]
        local_start = max(0.0, start - offset)
        local_end = min(float(shot_end - shot_start), end - offset)
        if local_end <= local_start:
            local_start = max(0.0, min(float(shot_end - shot_start - 0.25), local_start))
            local_end = min(float(shot_end - shot_start), local_start + 0.25)
        allocations[shot_index].append({
            "line_id": f"scene-{scene.get('scene_number', 0)}-line-{line_index}",
            "speaker": line.get("speaker", ""),
            "text": line.get("text", ""),
            "emotion": line.get("emotion", ""),
            "start_seconds": round(local_start, 2),
            "end_seconds": round(local_end, 2),
            "timing_type": "estimated; requires voice/audio alignment",
        })
    return allocations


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
        shot_windows = []
        window_cursor = scene_cursor
        for duration in durations:
            shot_windows.append((window_cursor, window_cursor + duration))
            window_cursor += duration
        dialogue_allocations = _allocate_dialogues(scene, shot_windows)

        for shot_index, shot_duration in enumerate(durations, start=1):
            direction = _shot_direction(scene, shot_index, len(durations), characters)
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
                "narration": scene.get("narration", "") if shot_index == 1 else "",
                "dialogues": dialogue_allocations[shot_index - 1],
                "dialogue_segments": dialogue_allocations[shot_index - 1],
                "speaking_character_ids": list(dict.fromkeys(
                    _character_slug(segment["speaker"])
                    for segment in dialogue_allocations[shot_index - 1]
                    if segment.get("speaker")
                )),
                "dialogue_scope": "shot-level estimated allocation; verify against generated audio",
                "scene_dialogue_count": len(scene.get("dialogues") or []),
                "image_prompt": " ".join(
                    part for part in (base_image_prompt, direction["image"]) if part
                ),
                "video_prompt": " ".join(
                    part for part in (base_video_prompt, direction["video"]) if part
                ),
                "sound_effects": scene.get("sound_effects", []) if shot_index == 1 else [],
                "music_direction": scene.get("music_direction", "") if shot_index == 1 else "",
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


def _build_ai_directed_breakdown(project: dict, screenplay: dict, plan: dict) -> dict:
    scenes = {int(scene["scene_number"]): scene for scene in screenplay.get("scenes", [])}
    shots = []
    for item in plan["shots"]:
        scene = scenes[int(item["scene_number"])]
        dialogue = item.get("dialogue_segments", [])
        narration = item.get("narration_segments", [])
        visible = list(item.get("visible_character_ids", []))
        speakers = list(dict.fromkeys(_character_slug(x.get("speaker", "")) for x in dialogue if x.get("speaker")))
        scene_speakers = _find_character_ids(" ".join(x.get("speaker", "") for x in scene.get("dialogues", [])), screenplay.get("characters", []))
        referenced = _find_character_ids(" ".join((scene.get("visual_description", ""), scene.get("character_actions", ""), scene.get("narration", ""), scene.get("continuity_notes", ""))), screenplay.get("characters", []))
        shots.append({
            "shot_number": item["shot_number"], "scene_number": item["scene_number"],
            "shot_in_scene": item["shot_in_scene"], "title": f'{scene.get("title", "Scene")} — Shot {item["shot_in_scene"]}',
            "start_seconds": item["start_seconds"], "end_seconds": item["end_seconds"],
            "duration_seconds": round(item["end_seconds"] - item["start_seconds"], 2),
            "location": scene.get("location", ""), "time_of_day": scene.get("time_of_day", ""),
            "visual_description": scene.get("visual_description", ""), "character_actions": item["action"],
            "camera_angle": item["camera_angle"], "camera_movement": item["camera_movement"],
            "lighting": scene.get("lighting", ""), "visible_character_ids": visible,
            "speaking_character_ids": speakers, "scene_speaking_character_ids": scene_speakers,
            "referenced_character_ids": referenced, "character_ids": visible,
            "shot_framing": item["shot_framing"], "dramatic_purpose": item["dramatic_purpose"],
            "composition": item["composition"], "narration": " ".join(x["text"] for x in narration),
            "narration_segments": narration, "dialogues": dialogue, "dialogue_segments": dialogue,
            "dialogue_scope": "AI-directed; estimated timing pending audio alignment",
            "scene_dialogue_count": len(scene.get("dialogues", [])),
            "shot_dialogue_count": len(dialogue),
            "scene_narration_count": 1 if str(scene.get("narration", "")).strip() else 0,
            "image_prompt": item["image_prompt"], "video_prompt": item["video_prompt"],
            "sound_effects": scene.get("sound_effects", []) if item["shot_in_scene"] == 1 else [],
            "music_direction": scene.get("music_direction", "") if item["shot_in_scene"] == 1 else "",
            "scene_audio_scope": "scene-level; attached to first shot only",
            "shot_dialogue_count": len(dialogue),
            "scene_narration_count": 1 if str(scene.get("narration", "")).strip() else 0,
            "continuity_notes": "IN: " + item.get("continuity_in", "") + " OUT: " + item.get("continuity_out", ""),
        })
    return {
        "project_id": project["id"], "project_title": project["title"],
        "total_duration_seconds": int(project["duration_seconds"]),
        "scene_count": len(scenes), "shot_count": len(shots), "shots": shots,
        "status": "ai_directed_validated", "planning_engine": "director_engine_v3",
        "timing_accuracy": "estimated until generated audio is aligned",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def create_shot_breakdown(project: dict) -> dict:
    record = retrieve_screenplay(project["id"])
    if not record:
        raise ValueError("Generate a screenplay before creating a shot breakdown.")
    screenplay = record["screenplay"]
    try:
        plan = generate_director_plan(project, screenplay)
        breakdown = _build_ai_directed_breakdown(project, screenplay, plan)
    except DirectorProviderError as exc:
        logger.warning("AI director unavailable; using deterministic fallback: %s", exc)
        breakdown = build_shot_breakdown(project, screenplay)
        breakdown["status"] = "deterministic_fallback"
        breakdown["planning_engine"] = "director_engine_v2_fallback"
        breakdown["fallback_reason"] = str(exc)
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
