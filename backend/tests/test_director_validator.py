from app.services.director_validator import validate_director_plan


def _screenplay():
    return {
        "characters": [{"name": "Neil"}],
        "scenes": [{
            "scene_number": 1, "duration_seconds": 4,
            "narration": "A memory returns.",
            "dialogues": [{"speaker": "Neil", "text": "Hello?", "emotion": "uncertain"}],
        }],
    }


def _shot():
    return {
        "shot_number": 1, "scene_number": 1, "shot_in_scene": 1,
        "start_seconds": 0, "end_seconds": 4,
        "dramatic_purpose": "Establish isolation", "shot_framing": "Wide",
        "camera_angle": "Eye level", "camera_movement": "Slow push",
        "visible_character_ids": ["neil"], "action": "Neil waits",
        "composition": "Neil isolated in the left third; empty room dominates",
        "image_prompt": "Complete standalone cinematic anime frame.",
        "video_prompt": "Complete standalone motion direction.",
        "dialogue_segments": [{
            "line_id": "s1d1", "speaker": "Neil", "text": "Hello?",
            "emotion": "uncertain", "start_seconds": 1, "end_seconds": 2,
        }],
        "narration_segments": [{
            "line_id": "s1n1", "speaker": "", "text": "A memory returns.",
            "emotion": "", "start_seconds": 0, "end_seconds": 1,
        }],
        "continuity_in": "Night, rain outside.",
        "continuity_out": "Neil remains seated.",
    }


def test_valid_plan_passes():
    assert validate_director_plan({"shots": [_shot()]}, _screenplay(), 4) == []


def test_rejects_timeline_gap_and_prompt_missing():
    shot = _shot()
    shot["start_seconds"] = 0.5
    shot["image_prompt"] = ""
    errors = validate_director_plan({"shots": [shot]}, _screenplay(), 4)
    assert any("gap or overlap" in error for error in errors)
    assert any("image_prompt" in error for error in errors)


def test_rejects_duplicated_dialogue_and_narration():
    first = _shot()
    second = _shot()
    second.update({
        "shot_number": 2, "shot_in_scene": 2,
        "start_seconds": 4, "end_seconds": 8,
    })
    errors = validate_director_plan({"shots": [first, second]}, _screenplay(), 8)
    assert any("Dialogue allocation mismatch" in error for error in errors)
    assert any("Narration allocation mismatch" in error for error in errors)


def test_rejects_unknown_visible_character_and_segment_outside_shot():
    shot = _shot()
    shot["visible_character_ids"] = ["tara"]
    shot["dialogue_segments"][0]["end_seconds"] = 5
    errors = validate_director_plan({"shots": [shot]}, _screenplay(), 4)
    assert any("unknown visible characters" in error for error in errors)
    assert any("out-of-bounds dialogue" in error for error in errors)


def test_rejects_unknown_dialogue_speaker():
    shot = _shot()
    shot["dialogue_segments"][0]["speaker"] = "Tara"
    errors = validate_director_plan({"shots": [shot]}, _screenplay(), 4)
    assert any("unknown dialogue speaker" in error for error in errors)


def test_rejects_duplicate_line_id():
    shot = _shot()
    shot["narration_segments"][0]["line_id"] = "s1d1"
    errors = validate_director_plan({"shots": [shot]}, _screenplay(), 4)
    assert any("duplicates timed segment line_id" in error for error in errors)


def test_rejects_nonsequential_shot_in_scene():
    shot = _shot()
    shot["shot_in_scene"] = 2
    errors = validate_director_plan({"shots": [shot]}, _screenplay(), 4)
    assert any("shot_in_scene values are not sequential" in error for error in errors)
