
import uuid
from datetime import datetime, timezone

from app.database import get_connection
from app.schemas.project import ProjectCreate


def create_project(data: ProjectCreate):
    project_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO projects (
                id, title, story_idea, duration_seconds,
                aspect_ratio, animation_style, status,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                data.title,
                data.story_idea,
                data.duration_seconds,
                data.aspect_ratio,
                data.animation_style,
                "draft",
                now,
                now,
            )
        )

    return get_project(project_id)


def get_project(project_id: str):
    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM projects WHERE id = ?",
            (project_id,)
        ).fetchone()

    return dict(row) if row else None


def list_projects():
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT * FROM projects ORDER BY created_at DESC"
        ).fetchall()

    return [dict(row) for row in rows]
