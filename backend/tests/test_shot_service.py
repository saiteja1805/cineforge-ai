from app.services.shot_service import build_shot_breakdown, _split_duration


def _project(duration=20):
    return {"id": "project-1", "title": "Test Film", "duration_seconds": duration}


def _scene(number, duration):
    return {
        "scene_number": number,
        "title": f"Scene {number}",
        "duration_seconds": duration,
        "location": "Apartment",
        "time_of_day": "Night",
        "visual_description": "Neil stands beside the rainy window.",
        "character_actions": "Neil looks at his phone.",
        "camera_angle": "Medium close-up",
        "camera_movement": "Slow push-in",
        "lighting": "Cool moonlight",
        "narration": "A memory returns.",
        "dialogues": [{"speaker": "Neil", "text": "Hello?", "emotion": "uncertain"}],
        "image_prompt": "Anime cinematic frame",
        "video_prompt": "Slow natural movement",
        "sound_effects": ["phone vibration"],
        "music_direction": "Soft piano",
        "continuity_notes": "Keep sweater consistent",
    }


def _characters():
    return [{
        "name": "Neil", "role": "Lead", "apparent_age": "24",
        "visual_description": "Young man", "hairstyle": "Black hair",
        "clothing": "Grey sweater", "personality": "Quiet",
        "voice_description": "Soft",
    }]


def test_split_duration_preserves_total_and_shots_are_bounded():
    for duration in range(1, 61):
        parts = _split_duration(duration)
        assert sum(parts) == duration
        assert all(1 <= part <= 8 for part in parts)
        if duration >= 3:
            assert all(part >= 3 for part in parts)


def test_build_shot_breakdown_has_contiguous_exact_timeline_and_character_ids():
    screenplay = {"characters": _characters(), "scenes": [_scene(1, 11), _scene(2, 9)]}
    result = build_shot_breakdown(_project(), screenplay)
    assert result["scene_count"] == 2
    assert result["total_duration_seconds"] == 20
    assert result["shots"][0]["start_seconds"] == 0
    assert result["shots"][-1]["end_seconds"] == 20
    assert result["shots"][0]["character_ids"] == ["neil"]
    for previous, current in zip(result["shots"], result["shots"][1:]):
        assert previous["end_seconds"] == current["start_seconds"]


def test_each_split_shot_gets_distinct_shot_direction():
    screenplay = {"characters": _characters(), "scenes": [_scene(1, 15)]}
    result = build_shot_breakdown(_project(15), screenplay)
    first, second = result["shots"]
    assert first["shot_framing"] != second["shot_framing"]
    assert first["image_prompt"] != second["image_prompt"]
    assert first["video_prompt"] != second["video_prompt"]


def test_character_detected_from_visual_description_without_dialogue():
    scene = _scene(1, 20)
    scene["dialogues"] = []
    result = build_shot_breakdown(
        _project(20),
        {"characters": _characters(), "scenes": [scene]},
    )
    assert result["shots"][0]["character_ids"] == ["neil"]


def test_rejects_screenplay_duration_mismatch():
    try:
        build_shot_breakdown(_project(20), {"characters": [], "scenes": [_scene(1, 19)]})
    except ValueError as exc:
        assert "does not match" in str(exc)
    else:
        raise AssertionError("Expected duration mismatch to fail")


def test_rejects_empty_scenes():
    try:
        build_shot_breakdown(_project(), {"characters": [], "scenes": []})
    except ValueError as exc:
        assert "no scenes" in str(exc)
    else:
        raise AssertionError("Expected empty screenplay to fail")
