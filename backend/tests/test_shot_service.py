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
    return [
        {"name": "Neil"},
        {"name": "Tara"},
    ]


def test_split_duration_preserves_total_and_shots_are_bounded():
    for duration in range(1, 61):
        parts = _split_duration(duration)
        assert sum(parts) == duration
        assert all(1 <= part <= 8 for part in parts)
        if duration >= 3:
            assert all(part >= 3 for part in parts)


def test_build_shot_breakdown_has_contiguous_exact_timeline_and_character_presence():
    screenplay = {"characters": _characters(), "scenes": [_scene(1, 11), _scene(2, 9)]}
    result = build_shot_breakdown(_project(), screenplay)
    assert result["scene_count"] == 2
    assert result["total_duration_seconds"] == 20
    assert result["shots"][0]["start_seconds"] == 0
    assert result["shots"][-1]["end_seconds"] == 20
    assert result["shots"][0]["visible_character_ids"] == ["neil"]
    assert result["shots"][0]["speaking_character_ids"] == ["neil"]
    assert result["shots"][0]["scene_speaking_character_ids"] == ["neil"]
    assert result["shots"][0]["dialogue_scope"].startswith("scene-level")
    assert result["shots"][0]["character_ids"] == ["neil"]
    for previous, current in zip(result["shots"], result["shots"][1:]):
        assert previous["end_seconds"] == current["start_seconds"]


def test_split_shots_have_distinct_coherent_prompts():
    screenplay = {"characters": _characters(), "scenes": [_scene(1, 15)]}
    result = build_shot_breakdown(_project(15), screenplay)
    first, second = result["shots"]
    assert first["shot_framing"] != second["shot_framing"]
    assert first["image_prompt"] != second["image_prompt"]
    assert first["video_prompt"] != second["video_prompt"]
    assert "close-up" in first["shot_framing"]
    assert "reaction" in second["shot_framing"]


def test_character_presence_separates_visible_speaking_and_referenced():
    scene = _scene(1, 20)
    scene["visual_description"] = "Neil sits alone beside a rainy window."
    scene["character_actions"] = "Neil watches the rain."
    scene["dialogues"] = [{"speaker": "Neil", "text": "Tara, I miss you."}]
    result = build_shot_breakdown(
        _project(20), {"characters": _characters(), "scenes": [scene]}
    )
    shot = result["shots"][0]
    assert shot["visible_character_ids"] == ["neil"]
    assert shot["speaking_character_ids"] == []
    assert shot["scene_speaking_character_ids"] == ["neil"]
    assert shot["referenced_character_ids"] == ["neil", "tara"]
    assert shot["character_ids"] == ["neil"]


def test_character_mentioned_only_in_dialogue_is_not_marked_visible():
    scene = _scene(1, 20)
    scene["visual_description"] = "Neil sits alone beside the rainy window."
    scene["character_actions"] = "Neil watches the rain."
    scene["dialogues"] = [{"speaker": "Neil", "text": "Tara is in my memories."}]
    result = build_shot_breakdown(
        _project(20), {"characters": _characters(), "scenes": [scene]}
    )
    assert result["shots"][0]["visible_character_ids"] == ["neil"]
    assert result["shots"][0]["referenced_character_ids"] == ["neil", "tara"]


def test_rear_view_instruction_does_not_request_a_frontal_closeup():
    scene = _scene(1, 15)
    scene["camera_angle"] = "Vertical low-angle shot from behind Neil"
    scene["visual_description"] = "Neil stands on a balcony looking at sunrise."
    scene["character_actions"] = "Neil opens the balcony doors."
    result = build_shot_breakdown(
        _project(15), {"characters": _characters(), "scenes": [scene]}
    )
    second = result["shots"][1]
    assert second["shot_framing"] == "rear-view environmental composition"
    assert "do not invent a frontal facial close-up" in second["image_prompt"]


def test_prop_insert_is_grounded_in_scene_content():
    scene = _scene(1, 15)
    scene["visual_description"] = "A rotary telephone vibrates on a wooden desk."
    scene["character_actions"] = "Neil's hand reaches toward the receiver."
    scene["camera_angle"] = "Top-down detail shot focusing on the phone."
    result = build_shot_breakdown(
        _project(15), {"characters": _characters(), "scenes": [scene]}
    )
    assert result["shots"][0]["shot_framing"] == "prop-focused close-up"
    assert "reaction" in result["shots"][1]["shot_framing"]
    assert "do not add a new prop" in result["shots"][1]["image_prompt"]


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



def test_explicit_closeup_in_visual_description_is_not_misclassified_as_establishing():
    scene = _scene(1, 15)
    scene["visual_description"] = "Close-up on the aged wooden table. The unplugged rotary telephone vibrates."
    scene["camera_angle"] = "Top-down vertical high-angle shot focusing on the illuminated phone."
    result = build_shot_breakdown(
        _project(15), {"characters": _characters(), "scenes": [scene]}
    )
    assert result["shots"][0]["shot_framing"] == "prop-focused close-up"
    assert result["shots"][1]["shot_framing"] == "character reaction medium close-up"


def test_closeup_character_scene_does_not_get_generic_phone_prop_insert():
    scene = _scene(1, 15)
    scene["visual_description"] = "Close-up of Neil's tearful face."
    scene["character_actions"] = "Neil speaks softly while holding a telephone receiver."
    scene["camera_angle"] = "Vertical close-up portrait of Neil."
    result = build_shot_breakdown(
        _project(15), {"characters": _characters(), "scenes": [scene]}
    )
    assert result["shots"][0]["shot_framing"] == "character performance close-up"
    assert result["shots"][1]["shot_framing"] != "story-prop detail insert"


def test_wide_landscape_scene_does_not_get_phone_prop_insert_on_second_shot():
    scene = _scene(1, 15)
    scene["visual_description"] = "Wide view of Neil and Tara on a coastal hill above the sea."
    scene["character_actions"] = "Tara turns toward Neil and smiles."
    scene["camera_angle"] = "Vertical wide establishing shot."
    result = build_shot_breakdown(
        _project(15), {"characters": _characters(), "scenes": [scene]}
    )
    assert result["shots"][0]["shot_framing"] == "scene-establishing composition"
    assert result["shots"][1]["shot_framing"] != "story-prop detail insert"



def test_establishing_angle_overrides_face_references_and_second_shot_is_specific_cutaway():
    scene = _scene(1, 15)
    scene["visual_description"] = (
        "Rain streams down a floor-to-ceiling window. Neil sits at a desk "
        "with a cold mug and a vintage telephone."
    )
    scene["character_actions"] = "Neil sits motionless, staring through the rain."
    scene["camera_angle"] = "Vertical low-angle establishing shot looking up at Neil."
    result = build_shot_breakdown(
        _project(15), {"characters": _characters(), "scenes": [scene]}
    )
    first, second = result["shots"]
    assert first["shot_framing"] == "scene-establishing composition"
    assert "ESTABLISHING WIDE" in first["image_prompt"]
    assert second["shot_framing"] == "environmental perspective composition"
    assert "foreground rain trails" in second["image_prompt"]
    assert first["image_prompt"] != second["image_prompt"]


def test_completed_coastal_transformation_uses_two_character_coverage():
    scene = _scene(1, 15)
    scene["visual_description"] = (
        "The apartment has completely transformed into a sunlit coastal hill. "
        "Neil stands on the left foreground and Tara stands on the hill crest."
    )
    scene["character_actions"] = "Tara turns toward Neil and smiles."
    scene["camera_angle"] = "Vertical wide establishing shot."
    result = build_shot_breakdown(
        _project(15), {"characters": _characters(), "scenes": [scene]}
    )
    assert result["shots"][0]["shot_framing"] == "scene-establishing composition"
    assert result["shots"][1]["shot_framing"] == "two-character medium-wide composition"
    assert "TWO-SHOT" in result["shots"][1]["image_prompt"]
    assert "not a transformation shot" in result["shots"][1]["image_prompt"]


def test_dialogue_lines_are_allocated_once_with_bounded_estimated_timing():
    scene = _scene(1, 15)
    scene["dialogues"] = [
        {"speaker": "Tara", "text": "Neil, are you still there?", "emotion": "gentle"},
        {"speaker": "Neil", "text": "Yes. I can hear you.", "emotion": "emotional"},
    ]
    result = build_shot_breakdown(
        _project(15), {"characters": _characters(), "scenes": [scene]}
    )
    segments = [
        segment
        for shot in result["shots"]
        for segment in shot["dialogue_segments"]
    ]
    assert len(segments) == 2
    assert len({segment["line_id"] for segment in segments}) == 2
    for shot in result["shots"]:
        for segment in shot["dialogue_segments"]:
            assert 0 <= segment["start_seconds"] < segment["end_seconds"]
            assert segment["end_seconds"] <= shot["duration_seconds"]
            assert segment["timing_type"].startswith("estimated")
    assert {segment["speaker"] for segment in segments} == {"Neil", "Tara"}
