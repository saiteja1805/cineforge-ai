from pydantic import BaseModel, Field


class TimedSegment(BaseModel):
    line_id: str
    speaker: str = ""
    text: str
    emotion: str = ""
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(gt=0)


class DirectorShot(BaseModel):
    shot_number: int = Field(ge=1)
    scene_number: int = Field(ge=1)
    shot_in_scene: int = Field(ge=1)
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(gt=0)
    dramatic_purpose: str
    shot_framing: str
    camera_angle: str
    camera_movement: str
    visible_character_ids: list[str] = Field(default_factory=list)
    action: str
    composition: str
    image_prompt: str
    video_prompt: str
    dialogue_segments: list[TimedSegment] = Field(default_factory=list)
    narration_segments: list[TimedSegment] = Field(default_factory=list)
    continuity_in: str = ""
    continuity_out: str = ""


class DirectorPlan(BaseModel):
    shots: list[DirectorShot] = Field(default_factory=list)
