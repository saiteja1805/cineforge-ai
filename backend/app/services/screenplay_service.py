
import json
from datetime import datetime, timezone

from app.database import get_connection
from app.integrations.gemini_provider import generate_screenplay
from app.integrations.ai_providers.registry import get_model_label


def create_screenplay(project: dict):
    screenplay = generate_screenplay(project)
    model_label = get_model_label("screenplay")

    screenplay_data = screenplay.model_dump(mode="json")
    created_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO screenplays (
                project_id,
                screenplay_json,
                model_name,
                created_at
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(project_id)
            DO UPDATE SET
                screenplay_json = excluded.screenplay_json,
                model_name = excluded.model_name,
                created_at = excluded.created_at
            """,
            (
                project["id"],
                json.dumps(screenplay_data),
                model_label,
                created_at,
            )
        )

    return {
        "project_id": project["id"],
        "status": "completed",
        "model": model_label,
        "created_at": created_at,
        "screenplay": screenplay_data,
    }


def retrieve_screenplay(project_id: str):
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT screenplay_json, model_name, created_at
            FROM screenplays
            WHERE project_id = ?
            """,
            (project_id,)
        ).fetchone()

    if row is None:
        return None

    return {
        "project_id": project_id,
        "status": "completed",
        "model": row["model_name"],
        "created_at": row["created_at"],
        "screenplay": json.loads(row["screenplay_json"]),
    }
