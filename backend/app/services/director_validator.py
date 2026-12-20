from collections import Counter
import re


def validate_director_plan(plan: dict, screenplay: dict, expected_duration: int,
                           min_shot_seconds: float = 1.0,
                           max_shot_seconds: float = 10.0) -> list[str]:
    errors = []
    shots = plan.get("shots") or []
    if not shots:
        return ["Director returned no shots."]

    scenes = screenplay.get("scenes", [])
    scene_map = {int(s["scene_number"]): s for s in scenes}
    scene_order = [int(s["scene_number"]) for s in scenes]
    scene_windows = {}
    scene_cursor = 0.0
    for scene in scenes:
        scene_start = scene_cursor
        scene_cursor += float(scene["duration_seconds"])
        scene_windows[int(scene["scene_number"])] = (scene_start, scene_cursor)

    valid_characters = {
        re.sub(r"[^a-z0-9]+", "-", str(c.get("name", "")).casefold()).strip("-")
        for c in screenplay.get("characters", [])
    }
    valid_speakers = {str(c.get("name", "")).strip().casefold()
                      for c in screenplay.get("characters", [])}
    source_dialogue = Counter(
        (int(s["scene_number"]), str(d.get("speaker", "")).strip(), str(d.get("text", "")).strip())
        for s in scenes for d in (s.get("dialogues") or [])
    )
    allocated_dialogue = Counter()
    source_narration = Counter(
        (int(s["scene_number"]), str(s.get("narration", "")).strip())
        for s in scenes if str(s.get("narration", "")).strip()
    )
    allocated_narration = Counter()
    seen_line_ids = set()
    cursor = 0.0
    last_scene_index = -1
    scene_shot_counts = Counter()
    scene_shot_indices = {}

    for index, shot in enumerate(shots, 1):
        if int(shot.get("shot_number", -1)) != index:
            errors.append(f"Shot numbering is not sequential at index {index}.")
        start, end = float(shot.get("start_seconds", -1)), float(shot.get("end_seconds", -1))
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
            continue
        scene_start, scene_end = scene_windows[scene_no]
        if start < scene_start - 0.02 or end > scene_end + 0.02:
            errors.append(f"Shot {index} crosses the boundary of scene {scene_no}.")
        scene_index = scene_order.index(scene_no)
        if scene_index < last_scene_index:
            errors.append(f"Shot {index} breaks screenplay scene order.")
        last_scene_index = scene_index
        scene_shot_counts[scene_no] += 1
        scene_shot_indices.setdefault(scene_no, []).append(int(shot.get("shot_in_scene", -1)))

        for field in ("dramatic_purpose", "shot_framing", "camera_angle", "camera_movement",
                      "action", "composition", "image_prompt", "video_prompt",
                      "continuity_in", "continuity_out"):
            if not str(shot.get(field, "")).strip():
                errors.append(f"Shot {index} is missing {field}.")

        unknown = set(shot.get("visible_character_ids") or []) - valid_characters
        if unknown:
            errors.append(f"Shot {index} references unknown visible characters: {sorted(unknown)}.")

        for kind, segments in (("dialogue", shot.get("dialogue_segments") or []),
                               ("narration", shot.get("narration_segments") or [])):
            for segment in segments:
                line_id = str(segment.get("line_id", "")).strip()
                if not line_id:
                    errors.append(f"Shot {index} has a {kind} segment without line_id.")
                elif line_id in seen_line_ids:
                    errors.append(f"Shot {index} duplicates timed segment line_id {line_id}.")
                else:
                    seen_line_ids.add(line_id)
                a = float(segment.get("start_seconds", -1))
                b = float(segment.get("end_seconds", 0))
                if a < 0 or b <= a or b > duration + 0.02:
                    errors.append(f"Shot {index} has invalid or out-of-bounds {kind} timing.")
                if kind == "dialogue":
                    speaker = str(segment.get("speaker", "")).strip()
                    if speaker.casefold() not in valid_speakers:
                        errors.append(f"Shot {index} has unknown dialogue speaker {speaker!r}.")
                    key = (scene_no, speaker, str(segment.get("text", "")).strip())
                    allocated_dialogue[key] += 1
                else:
                    key = (scene_no, str(segment.get("text", "")).strip())
                    allocated_narration[key] += 1

    if abs(cursor - expected_duration) > 0.02:
        errors.append(f"Timeline ends at {cursor:.2f}s, expected {expected_duration}s.")

    for scene_no in scene_order:
        indices = scene_shot_indices.get(scene_no, [])
        if not indices:
            errors.append(f"Scene {scene_no} has no shots.")
            continue
        if indices != list(range(1, len(indices) + 1)):
            errors.append(f"Scene {scene_no} shot_in_scene values are not sequential.")
        first = next(s for s in shots if int(s.get("scene_number", -1)) == scene_no)
        last = next(s for s in reversed(shots) if int(s.get("scene_number", -1)) == scene_no)
        expected_start, expected_end = scene_windows[scene_no]
        if abs(float(first["start_seconds"]) - expected_start) > 0.02 or abs(float(last["end_seconds"]) - expected_end) > 0.02:
            errors.append(f"Shots do not cover the complete time window of scene {scene_no}.")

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

    # Conservative semantic checks for continuity constraints grounded in the screenplay.
    screenplay_text = " ".join(str(scene.get(key, "") or "") for scene in scenes
        for key in ("visual_description", "character_actions", "image_prompt", "video_prompt", "continuity_notes")).casefold()
    cord_is_severed = bool(re.search(r"\b(severed|cut|disconnected|unplugged)\b.{0,35}\b(cord|wire|cable)\b|\b(cord|wire|cable)\b.{0,35}\b(severed|cut|disconnected|unplugged)\b", screenplay_text))
    for index, shot in enumerate(shots, 1):
        shot_text = " ".join(str(shot.get(key, "") or "") for key in
            ("action", "composition", "image_prompt", "video_prompt", "continuity_in", "continuity_out")).casefold()
        visible = set(shot.get("visible_character_ids") or [])
        if cord_is_severed and re.search(r"\b(cord|wire|cable)\b", shot_text):
            if not re.search(r"\b(severed|cut|disconnected|unplugged)\b", shot_text):
                errors.append(f"Shot {index} loses the established severed/disconnected cord state.")
            if re.search(r"\b(clutching|holding|gripping)\s+(the\s+)?(phone\s+)?cord\b", shot_text):
                errors.append(f"Shot {index} confuses the disconnected cord with the receiver.")
        if re.search(r"\btara\b", shot_text) and re.search(r"\b(dissolv|disintegrat|vanish|fade)\w*\b", shot_text) and "tara" not in visible:
            errors.append(f"Shot {index} depicts Tara dissolving but omits tara from visible_character_ids.")
        if re.search(r"\b(rear[- ]view|from behind|back-facing)\b", shot_text) and re.search(r"\b(turn|turns|turning|rotate|rotates)\b.{0,30}\b(toward|to face)\s+(the\s+)?camera\b", shot_text):
            errors.append(f"Shot {index} violates its rear-view camera constraint.")
        if {"neil", "tara"}.issubset(visible):
            composition = str(shot.get("composition", "")).casefold()
            positions = bool(re.search(r"\b(left|right|foreground|background|center|centre)\b", composition))
            scale = bool(re.search(r"\b(scale|larger|smaller|nearer|farther|closer|distant|mid[- ]ground)\b", composition))
            if not positions or not scale:
                errors.append(f"Shot {index} needs explicit two-character positions and relative scale/distance.")
        for segment in shot.get("dialogue_segments") or []:
            words = len(str(segment.get("text", "")).split())
            segment_duration = float(segment.get("end_seconds", 0)) - float(segment.get("start_seconds", 0))
            if segment_duration > 0 and words / segment_duration > 4.5:
                errors.append(f"Shot {index} dialogue segment is too dense for natural delivery (>4.5 words/second).")

    return errors
