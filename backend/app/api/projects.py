
from fastapi import APIRouter, HTTPException, status

from app.schemas.project import ProjectCreate, ProjectResponse
from app.services.project_service import (
    create_project,
    get_project,
    list_projects,
)

router = APIRouter(
    prefix="/api/v1/projects",
    tags=["Projects"]
)


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED
)
def create_new_project(data: ProjectCreate):
    return create_project(data)


@router.get("", response_model=list[ProjectResponse])
def get_all_projects():
    return list_projects()


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project_by_id(project_id: str):
    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    return project
