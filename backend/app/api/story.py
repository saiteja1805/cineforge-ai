
from fastapi import APIRouter, HTTPException

from app.services.project_service import get_project
from app.services.story_service import (
    generate_production_plan,
    save_production_plan,
    get_production_plan,
)

router = APIRouter(
    prefix="/api/v1/projects",
    tags=["Story Intelligence"]
)


@router.post("/{project_id}/production-plan")
def create_production_plan(project_id: str):
    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    plan = generate_production_plan(project)
    save_production_plan(project_id, plan)

    return {
        "message": "Production plan created successfully",
        "plan": plan
    }


@router.get("/{project_id}/production-plan")
def retrieve_production_plan(project_id: str):
    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    plan = get_production_plan(project_id)

    if not plan:
        raise HTTPException(
            status_code=404,
            detail="Production plan not found"
        )

    return plan
