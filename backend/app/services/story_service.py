
from datetime import datetime, timezone
import json

from app.database import get_connection


STORY_BEATS = [
    {
        "name": "Opening",
        "purpose": "Establish the world, protagonist and emotional atmosphere."
    },
    {
        "name": "Introduction",
        "purpose": "Introduce the central situation and important relationships."
    },
    {
        "name": "Inciting Incident",
        "purpose": "Introduce the event that changes the protagonist's situation."
    },
    {
        "name": "Rising Conflict",
        "purpose": "Build tension through obstacles and emotional developments."
    },
    {
        "name": "Turning Point",
        "purpose": "Reveal an important truth or force a difficult decision."
    },
    {
        "name": "Climax",
        "purpose": "Deliver the central emotional or dramatic moment."
    },
    {
        "name": "Resolution",
        "purpose": "Show the consequences of the protagonist's decision."
    },
    {
        "name": "Closing",
        "purpose": "End with a memorable image or emotional message."
    }
]


def generate_production_plan(project):
    duration = project["duration_seconds"]
    scene_count = min(12, max(6, round(duration / 15)))

    selected_beats = STORY_BEATS[:scene_count]
    base_duration = duration // scene_count
    remainder = duration % scene_count

    scenes = []

    for index, beat in enumerate(selected_beats):
        scene_duration = base_duration + (
            1 if index < remainder else 0
        )

        scenes.append({
            "scene_number": index + 1,
            "title": beat["name"],
            "duration_seconds": scene_duration,
            "story_purpose": beat["purpose"],
            "story_context": project["story_idea"],
            "visual_prompt": (
                f"Create a cinematic anime scene for the story: "
                f"{project['story_idea']}. "
                f"Scene purpose: {beat['purpose']} "
                f"Visual style: {project['animation_style']}. "
                f"Aspect ratio: {project['aspect_ratio']}."
            ),
            "motion_prompt": (
                "Use natural character movement, expressive facial "
                "animation and cinematic camera movement. "
                "Avoid unnecessary movement and preserve visual continuity."
            ),
            "audio_direction": (
                "Use emotional background music appropriate to "
                "the scene's narrative purpose."
            ),
            "narration_status": "awaiting_script_generation"
        })

    return {
        "project_id": project["id"],
        "project_title": project["title"],
        "total_duration_seconds": duration,
        "animation_style": project["animation_style"],
        "aspect_ratio": project["aspect_ratio"],
        "generation_method": "deterministic_planner",
        "script_status": "awaiting_llm_generation",
        "scenes": scenes,
        "created_at": datetime.now(timezone.utc).isoformat()
    }


def save_production_plan(project_id, plan):
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO production_plans (
                project_id, plan_json, created_at
            )
            VALUES (?, ?, ?)
            ON CONFLICT(project_id)
            DO UPDATE SET
                plan_json = excluded.plan_json,
                created_at = excluded.created_at
            """,
            (
                project_id,
                json.dumps(plan),
                plan["created_at"]
            )
        )


def get_production_plan(project_id):
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT plan_json
            FROM production_plans
            WHERE project_id = ?
            """,
            (project_id,)
        ).fetchone()

    if row is None:
        return None

    return json.loads(row["plan_json"])
