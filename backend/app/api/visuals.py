
from fastapi import APIRouter, HTTPException

from app.services.project_service import get_project

from app.services.visual_service import (
    prepare_character_assets,
    create_visual_asset,
    list_visual_assets,
)

from fastapi import HTTPException
from app.services.image_generation_service import (
    generate_character_image,
)

from fastapi import UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from pathlib import Path

from app.services.image_import_service import (
    import_character_image,
)

router = APIRouter(
    prefix="/api/v1/projects",
    tags=["Visual Generation"]
)


@router.post("/{project_id}/visuals/prepare-characters")
def prepare_project_character_assets(project_id: str):

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    try:
        assets = prepare_character_assets(project_id)

        created = []

        for asset in assets:
            result = create_visual_asset(
                project_id=project_id,
                asset_type=asset["asset_type"],
                asset_name=asset["asset_name"],
                prompt=asset["prompt"],
                character_id=asset["character_id"]
            )

            created.append(result)

        return {
            "message": "Character visual assets prepared",
            "count": len(created),
            "assets": created
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )


@router.get("/{project_id}/visuals")
def get_project_visuals(project_id: str):

    project = get_project(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    return {
        "project_id": project_id,
        "assets": list_visual_assets(project_id)
    }
    
@router.post("/{project_id}/visuals/{asset_id}/generate")
def generate_visual(
    project_id: str,
    asset_id: str,
):
    try:
        return generate_character_image(
            project_id=project_id,
            asset_id=asset_id,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        )

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Image generation failed: {str(exc)}",
        )
        
@router.post("/{project_id}/visuals/{asset_id}/upload")
def upload_character_image(
    project_id: str,
    asset_id: str,
    file: UploadFile = File(...),
):
    try:
        return import_character_image(
            project_id=project_id,
            asset_id=asset_id,
            uploaded_file=file,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Image import failed: {str(exc)}",
        )
        
@router.get("/{project_id}/visuals/{asset_id}/image")
def get_character_image(
    project_id: str,
    asset_id: str,
):
    from app.database import get_connection

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT file_path
            FROM visual_assets
            WHERE id = ? AND project_id = ?
            """,
            (asset_id, project_id),
        ).fetchone()

    if row is None or not row["file_path"]:
        raise HTTPException(
            status_code=404,
            detail="Image not found.",
        )

    image_path = Path(row["file_path"])

    if not image_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Image file is missing.",
        )

    return FileResponse(image_path)
