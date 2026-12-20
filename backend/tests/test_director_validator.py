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

 
def test_rejects_severed_cord_state_loss_and_receiver_confusion():
    screenplay = _screenplay()
    screenplay["scenes"][0]["visual_description"] = "A severed telephone cord lies unplugged on the desk."
    shot = _shot()
    shot["action"] = "Neil clutches the cord tightly."
    shot["image_prompt"] = "Neil holding the phone cord."
    errors = validate_director_plan({"shots": [shot]}, screenplay, 4)
    assert any("severed/disconnected cord state" in error for error in errors)
    assert any("confuses the disconnected cord with the receiver" in error for error in errors)


def test_rejects_dissolving_character_missing_from_visible_ids():
    screenplay = _screenplay()
    screenplay["characters"].append({"name": "Tara"})
    shot = _shot()
    shot["action"] = "Tara dissolves into golden particles."
    errors = validate_director_plan({"shots": [shot]}, screenplay, 4)
    assert any("omits tara from visible_character_ids" in error for error in errors)


def test_rejects_rear_view_turn_toward_camera():
    shot = _shot()
    shot["video_prompt"] = "Rear-view shot; Neil turns toward the camera."
    errors = validate_director_plan({"shots": [shot]}, _screenplay(), 4)
    assert any("rear-view camera constraint" in error for error in errors)


def test_rejects_underspecified_two_character_blocking():
    screenplay = _screenplay()
    screenplay["characters"].append({"name": "Tara"})
    shot = _shot()
    shot["visible_character_ids"] = ["neil", "tara"]
    shot["composition"] = "Neil and Tara stand together."
    errors = validate_director_plan({"shots": [shot]}, screenplay, 4)
    assert any("explicit two-character positions and relative scale/distance" in error for error in errors)


def test_rejects_dialogue_timing_that_is_too_dense():
    shot = _shot()
    shot["dialogue_segments"][0].update({"text": "This is a very long sentence that cannot be spoken naturally in one second", "start_seconds": 1, "end_seconds": 2})
    screenplay = _screenplay()
    screenplay["scenes"][0]["dialogues"][0]["text"] = shot["dialogue_segments"][0]["text"]
    errors = validate_director_plan({"shots": [shot]}, screenplay, 4)
    assert any("too dense for natural delivery" in error for error in errors)



def test_allows_explicit_instruction_not_to_turn_toward_camera():
    shot = _shot()
    shot["camera_angle"] = "Rear view from behind Neil"
    shot["video_prompt"] = (
        "Keep Neil back-facing. Do not turn or rotate toward the camera; "
        "the camera glides forward behind him toward the sunrise."
    )
    assert validate_director_plan({"shots": [shot]}, _screenplay(), 4) == []



def test_accepts_fully_specified_two_character_blocking():
    screenplay = _screenplay()
    screenplay["characters"].append({"name": "Tara"})
    shot = _shot()
    shot["visible_character_ids"] = ["neil", "tara"]
    shot["composition"] = (
        "Neil is in the left foreground, larger in frame; Tara is in the right midground "
        "approximately 4 metres away and appears smaller; Neil looks screen-right toward Tara "
        "and Tara looks screen-left toward Neil."
    )
    assert validate_director_plan({"shots": [shot]}, screenplay, 4) == []


def test_rejects_two_character_blocking_without_both_eyelines():
    screenplay = _screenplay()
    screenplay["characters"].append({"name": "Tara"})
    shot = _shot()
    shot["visible_character_ids"] = ["neil", "tara"]
    shot["composition"] = (
        "Neil is left foreground; Tara is right background, 4 metres away and smaller."
    )
    errors = validate_director_plan({"shots": [shot]}, screenplay, 4)
    assert any("both eyeline directions" in error for error in errors)


def test_rejects_rear_view_looking_back_toward_camera():
    shot = _shot()
    shot["camera_angle"] = "Rear view from behind Neil"
    shot["video_prompt"] = "Neil looks back over his shoulder toward the camera."
    errors = validate_director_plan({"shots": [shot]}, _screenplay(), 4)
    assert any("rear-view camera constraint" in error for error in errors)


def test_rejects_reconnected_severed_cord():
    screenplay = _screenplay()
    screenplay["scenes"][0]["visual_description"] = "A severed telephone cord lies unplugged on the desk."
    shot = _shot()
    shot["action"] = "The disconnected cord is attached to the phone again."
    errors = validate_director_plan({"shots": [shot]}, screenplay, 4)
    assert any("reconnects the established severed/disconnected cord" in error for error in errors)


def test_allows_handset_while_severed_cord_remains_untouched():
    screenplay = _screenplay()
    screenplay["scenes"][0]["visual_description"] = "A severed telephone cord lies unplugged on the desk."
    shot = _shot()
    shot["action"] = "Neil holds the receiver while the severed cord remains detached and untouched on the desk."
    shot["image_prompt"] = "Neil holds the handset; the severed unplugged cord rests separately on the desk."
    assert validate_director_plan({"shots": [shot]}, screenplay, 4) == []



def test_allows_negated_cord_connection_language():
    screenplay = _screenplay()
    screenplay["scenes"][0]["visual_description"] = "A severed telephone cord lies unplugged on the desk."
    shot = _shot()
    shot["action"] = "The cord remains disconnected and is not attached to the telephone."
    shot["image_prompt"] = "Show the severed cord, never reconnect it or plug it in."
    errors = validate_director_plan({"shots": [shot]}, screenplay, 4)
    assert not any("reconnects the established" in error for error in errors)


def test_rejects_affirmative_cord_reconnection_despite_other_negation():
    screenplay = _screenplay()
    screenplay["scenes"][0]["visual_description"] = "A severed telephone cord lies unplugged on the desk."
    shot = _shot()
    shot["action"] = "The cord is not handled. It is connected to the phone again."
    errors = validate_director_plan({"shots": [shot]}, screenplay, 4)
    assert any("reconnects the established" in error for error in errors)


def test_rejects_active_cord_manipulation_with_inflected_verb():
    screenplay = _screenplay()
    screenplay["scenes"][0]["visual_description"] = "A severed telephone cord lies unplugged on the desk."
    shot = _shot()
    shot["action"] = "Neil tightly clutches the cord while crying."
    errors = validate_director_plan({"shots": [shot]}, screenplay, 4)
    assert any("confuses the disconnected cord with the receiver" in error for error in errors)


def test_rejects_cord_glowing_without_preserving_detached_state():
    screenplay = _screenplay()
    screenplay["scenes"][0]["visual_description"] = "A severed telephone cord lies unplugged on the desk."
    shot = _shot()
    shot["video_prompt"] = "The telephone cord glows with vibrant warmth."
    errors = validate_director_plan({"shots": [shot]}, screenplay, 4)
    assert any("severed/disconnected cord state" in error for error in errors)


def test_allows_explicit_prohibition_against_touching_cord():
    screenplay = _screenplay()
    screenplay["scenes"][0]["visual_description"] = "A severed telephone cord lies unplugged on the desk."
    shot = _shot()
    shot["action"] = "The severed cord remains detached; Neil must never touch the cord."
    assert validate_director_plan({"shots": [shot]}, screenplay, 4) == []
