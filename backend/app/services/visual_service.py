
import uuid
from datetime import datetime, timezone

from app.database import get_connection
from app.services.character_service import retrieve_character_bible


def prepare_character_assets(project_id: str):

    bible = retrieve_character_bible(project_id)

    if not bible:
        raise ValueError("Character Bible not found.")

    assets = []

    for character in bible["characters"]:

        assets.append({
            "character_id": character["character_id"],
            "character_name": character["name"],
            "asset_type": "character_reference",
            "asset_name": f"{character['name']} Reference Sheet",
            "prompt": character["reference_prompt"]
        })

    return assets


def create_visual_asset(
    project_id: str,
    asset_type: str,
    asset_name: str,
    prompt: str,
    character_id: str = None,
    provider: str = "manual"
):

    asset_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO visual_assets (
                id, project_id, character_id,
                asset_type, asset_name, file_path,
                prompt, provider, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                asset_id,
                project_id,
                character_id,
                asset_type,
                asset_name,
                None,
                prompt,
                provider,
                "pending",
                now
            )
        )

    return {
        "id": asset_id,
        "project_id": project_id,
        "character_id": character_id,
        "asset_type": asset_type,
        "asset_name": asset_name,
        "prompt": prompt,
        "provider": provider,
        "status": "pending",
        "created_at": now
    }


def list_visual_assets(project_id: str):

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM visual_assets
            WHERE project_id = ?
            ORDER BY created_at DESC
            """,
            (project_id,)
        ).fetchall()

    return [dict(row) for row in rows]
