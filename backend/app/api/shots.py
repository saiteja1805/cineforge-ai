from fastapi import APIRouter, HTTPException

from app.services.project_service import get_project
from app.services.shot_service import (
    create_shot_breakdown,
    retrieve_shot_breakdown,
)

router = APIRouter(prefix="/api/v1/projects", tags=["Shot Planning"])


@router.post("/{project_id}/shots/plan")
def create_project_shot_breakdown(project_id: str):
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        return create_shot_breakdown(project)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{project_id}/shots")
def get_project_shot_breakdown(project_id: str):
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    breakdown = retrieve_shot_breakdown(project_id)
    if not breakdown:
        raise HTTPException(
            status_code=404,
            detail="Shot breakdown not found. Create it with POST /shots/plan.",
        )
    return breakdown
