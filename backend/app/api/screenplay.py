
from fastapi import APIRouter, HTTPException

from app.services.project_service import get_project

from app.services.screenplay_service import (
    create_screenplay,
    retrieve_screenplay,
)

from app.integrations.gemini_provider import GeminiProviderError


router = APIRouter(
    prefix="/api/v1/projects",
    tags=["AI Screenplay"]
)


# POST: Generate a new screenplay
@router.post("/{project_id}/screenplay")
def generate_project_screenplay(project_id: str):

    print("\nSCREENPLAY REQUEST RECEIVED")

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    try:
        print("Calling Gemini API...")

        result = create_screenplay(project)

        print("Screenplay generation completed!")

        return result

    except GeminiProviderError as exc:

        print(f"Gemini error: {exc}")

        raise HTTPException(
            status_code=502,
            detail=str(exc)
        )


# GET: Retrieve an existing screenplay
@router.get("/{project_id}/screenplay")
def get_project_screenplay(project_id: str):

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    screenplay = retrieve_screenplay(project_id)

    if not screenplay:
        raise HTTPException(
            status_code=404,
            detail="Screenplay not generated yet"
        )

    return screenplay
