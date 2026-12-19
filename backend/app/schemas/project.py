
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    story_idea: str = Field(min_length=10, max_length=10000)

    duration_seconds: int = Field(
        default=90,
        ge=60,
        le=180
    )

    aspect_ratio: Literal["16:9", "9:16"] = "9:16"

    animation_style: str = Field(
        default="cinematic anime",
        min_length=2,
        max_length=100
    )


class ProjectResponse(BaseModel):
    id: str
    title: str
    story_idea: str
    duration_seconds: int
    aspect_ratio: str
    animation_style: str
    status: str
    created_at: datetime
    updated_at: datetime
