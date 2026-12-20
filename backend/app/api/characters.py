
from fastapi import APIRouter, HTTPException

from app.services.project_service import get_project

from app.services.character_service import (
    create_character_bible,
    retrieve_character_bible,
)

router = APIRouter(
    prefix="/api/v1/projects",
    tags=["Character Consistency"]
)


@router.post("/{project_id}/characters")
def generate_character_bible(project_id: str):

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    try:
        bible = create_character_bible(project_id)

        return {
            "message": "Character bible created successfully",
            "bible": bible
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )


@router.get("/{project_id}/characters")
def get_character_bible(project_id: str):

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    bible = retrieve_character_bible(project_id)

    if not bible:
        raise HTTPException(
            status_code=404,
            detail="Character bible not generated yet"
        )

    return bible
