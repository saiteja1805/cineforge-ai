
from pydantic import BaseModel, Field


class DialogueLine(BaseModel):
    speaker: str
    text: str
    emotion: str


class Character(BaseModel):
    name: str
    role: str
    apparent_age: str
    visual_description: str
    hairstyle: str
    clothing: str
    personality: str
    voice_description: str


class Scene(BaseModel):
    scene_number: int
    title: str
    duration_seconds: int

    location: str
    time_of_day: str

    visual_description: str
    character_actions: str

    camera_angle: str
    camera_movement: str
    lighting: str

    narration: str
    dialogues: list[DialogueLine]

    image_prompt: str
    video_prompt: str

    sound_effects: list[str]
    music_direction: str
    continuity_notes: str


class Screenplay(BaseModel):
    title: str
    logline: str
    synopsis: str
    central_theme: str
    emotional_tone: str
    narration_language: str

    characters: list[Character]
    scenes: list[Scene]

    ending_message: str
    final_visual: str


class ScreenplayResponse(BaseModel):
    project_id: str
    status: str
    screenplay: Screenplay
