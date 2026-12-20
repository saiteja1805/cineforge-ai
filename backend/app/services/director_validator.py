from collections import Counter
import re


def validate_director_plan(plan: dict, screenplay: dict, expected_duration: int,
                           min_shot_seconds: float = 1.0,
                           max_shot_seconds: float = 10.0) -> list[str]:
    errors = []
    shots = plan.get("shots") or []
    if not shots:
        return ["Director returned no shots."]
    cursor = 0.0
    scene_map = {int(s["scene_number"]): s for s in screenplay.get("scenes", [])}
    valid_characters = {re.sub(r"[^a-z0-9]+", "-", str(c.get("name", "")).casefold()).strip("-") for c in screenplay.get("characters", [])}
    source_dialogue = Counter((int(s["scene_number"]), str(d.get("speaker", "")).strip(), str(d.get("text", "")).strip()) for s in screenplay.get("scenes", []) for d in (s.get("dialogues") or []))
    allocated_dialogue = Counter()
    source_narration = Counter((int(s["scene_number"]), str(s.get("narration", "")).strip()) for s in screenplay.get("scenes", []) if str(s.get("narration", "")).strip())
    allocated_narration = Counter()
    for index, shot in enumerate(shots, 1):
        start, end = float(shot.get("start_seconds", -1)), float(shot.get("end_seconds", -1))
        if int(shot.get("shot_number", -1)) != index:
            errors.append(f"Shot numbering is not sequential at index {index}.")
        if start < 0 or end <= start:
            errors.append(f"Shot {index} has an invalid time range.")
            continue
        if abs(start - cursor) > 0.02:
            errors.append(f"Shot {index} creates a timeline gap or overlap at {cursor:.2f}s.")
        cursor = end
        duration = end - start
        if duration < min_shot_seconds or duration > max_shot_seconds:
            errors.append(f"Shot {index} duration {duration:.2f}s is outside allowed bounds.")
        scene_no = int(shot.get("scene_number", -1))
        if scene_no not in scene_map:
            errors.append(f"Shot {index} references unknown scene {scene_no}.")
        for field in ("dramatic_purpose", "shot_framing", "camera_angle", "camera_movement", "action", "composition", "image_prompt", "video_prompt"):
            if not str(shot.get(field, "")).strip():
                errors.append(f"Shot {index} is missing {field}.")
        unknown = set(shot.get("visible_character_ids") or []) - valid_characters
        if unknown:
            errors.append(f"Shot {index} references unknown visible characters: {sorted(unknown)}.")
        for segment in shot.get("dialogue_segments") or []:
            key = (scene_no, str(segment.get("speaker", "")).strip(), str(segment.get("text", "")).strip())
            allocated_dialogue[key] += 1
            a, b = float(segment.get("start_seconds", -1)), float(segment.get("end_seconds", 0))
            if a < 0 or b <= a or b > duration + 0.02:
                errors.append(f"Shot {index} has invalid or out-of-bounds dialogue timing.")
        for segment in shot.get("narration_segments") or []:
            key = (scene_no, str(segment.get("text", "")).strip())
            allocated_narration[key] += 1
            a, b = float(segment.get("start_seconds", -1)), float(segment.get("end_seconds", 0))
            if a < 0 or b <= a or b > duration + 0.02:
                errors.append(f"Shot {index} has invalid or out-of-bounds narration timing.")
    if abs(cursor - expected_duration) > 0.02:
        errors.append(f"Timeline ends at {cursor:.2f}s, expected {expected_duration}s.")
    for key, count in source_dialogue.items():
        if allocated_dialogue[key] != count:
            errors.append(f"Dialogue allocation mismatch for scene {key[0]} / {key[1]}.")
    for key in allocated_dialogue:
        if key not in source_dialogue:
            errors.append(f"Director invented dialogue in scene {key[0]} / {key[1]}.")
    for key, count in source_narration.items():
        if allocated_narration[key] != count:
            errors.append(f"Narration allocation mismatch in scene {key[0]}.")
    for key in allocated_narration:
        if key not in source_narration:
            errors.append(f"Director invented narration in scene {key[0]}.")
    return errors
