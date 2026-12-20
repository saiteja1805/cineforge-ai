
import json
import re
from datetime import datetime, timezone

from app.database import get_connection
from app.services.screenplay_service import retrieve_screenplay


def create_character_id(name: str) -> str:
    slug = re.sub(
        r"[^a-z0-9]+",
        "-",
        name.lower()
    ).strip("-")

    return slug or "character"


def retrieve_master_reference(project_id: str, character_id: str):
    """
    Retrieve the latest completed character reference image.
    Returns None if no completed reference is available.
    """

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT id, file_path, provider, status
            FROM visual_assets
            WHERE project_id = ?
              AND character_id = ?
              AND asset_type = 'character_reference'
              AND status = 'completed'
              AND file_path IS NOT NULL
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (project_id, character_id)
        ).fetchone()

    if not row:
        return None

    return {
        "asset_id": row["id"],
        "file_path": str(row["file_path"]).replace("\\", "/"),
        "provider": row["provider"],
        "status": row["status"],
        "is_master_reference": True
    }


def build_character_profile(
    character: dict,
    master_reference: dict = None
) -> dict:

    character_id = create_character_id(character["name"])

    identity = (
        f"Character name: {character['name']}. "
        f"Role: {character['role']}. "
        f"Apparent age: {character['apparent_age']}. "
        f"Visual appearance: {character['visual_description']}. "
        f"Hairstyle: {character['hairstyle']}. "
        f"Clothing: {character['clothing']}."
    )

    reference_prompt = f"""
Create a professional cinematic anime character reference sheet.

CHARACTER IDENTITY:
{identity}

PERSONALITY:
{character['personality']}

VOICE:
{character['voice_description']}

REFERENCE SHEET REQUIREMENTS:

- Show the same character consistently.
- Include front-facing full-body view.
- Include side profile view.
- Include three-quarter view.
- Include a clear facial close-up.
- Show recognizable facial features.
- Preserve hairstyle, clothing and proportions.
- Use a clean, neutral background.
- Maintain consistent artistic direction.
- Do not introduce additional characters.
- Do not change the character's identity between views.
"""

    continuity_rules = [
        "Preserve the same facial identity.",
        "Preserve hairstyle and hair colour.",
        "Preserve clothing unless a scripted change occurs.",
        "Preserve apparent age and body proportions.",
        "Maintain the established animation style."
    ]

    if master_reference:
        continuity_rules.extend([
            "Use the approved master reference image as the primary visual identity source.",
            "Do not redesign the character based only on the written description.",
            "Match facial proportions, eye shape, hair silhouette and clothing to the master reference.",
            "Maintain the same character identity across every generated scene."
        ])

    return {
        "character_id": character_id,
        "name": character["name"],
        "role": character["role"],
        "apparent_age": character["apparent_age"],

        "visual_identity": {
            "visual_description": character["visual_description"],
            "hairstyle": character["hairstyle"],
            "clothing": character["clothing"]
        },

        "personality": character["personality"],
        "voice_description": character["voice_description"],

        "reference_prompt": reference_prompt.strip(),

        "master_reference": master_reference,

        "has_master_reference": master_reference is not None,

        "continuity_rules": continuity_rules
    }


def create_character_bible(project_id: str):

    screenplay_record = retrieve_screenplay(project_id)

    if not screenplay_record:
        raise ValueError(
            "Generate a screenplay before creating a character bible."
        )

    screenplay = screenplay_record["screenplay"]

    characters = screenplay.get("characters", [])

    if not characters:
        raise ValueError(
            "The screenplay does not contain any characters."
        )

    profiles = []

    for character in characters:
        character_id = create_character_id(character["name"])

        master_reference = retrieve_master_reference(
            project_id,
            character_id
        )

        profile = build_character_profile(
            character,
            master_reference
        )

        profiles.append(profile)

    character_ids = [
        profile["character_id"]
        for profile in profiles
    ]

    if len(character_ids) != len(set(character_ids)):
        raise ValueError(
            "Duplicate character names found. "
            "Resolve duplicate identities before proceeding."
        )

    characters_with_reference = sum(
        1
        for profile in profiles
        if profile["has_master_reference"]
    )

    bible = {
        "project_id": project_id,
        "screenplay_title": screenplay["title"],
        "character_count": len(profiles),
        "characters_with_master_reference": characters_with_reference,
        "characters": profiles,
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO character_bibles (
                project_id,
                bible_json,
                created_at
            )
            VALUES (?, ?, ?)
            ON CONFLICT(project_id)
            DO UPDATE SET
                bible_json = excluded.bible_json,
                created_at = excluded.created_at
            """,
            (
                project_id,
                json.dumps(bible),
                bible["created_at"]
            )
        )

    return bible


def retrieve_character_bible(project_id: str):

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT bible_json
            FROM character_bibles
            WHERE project_id = ?
            """,
            (project_id,)
        ).fetchone()

    if not row:
        return None

    return json.loads(row["bible_json"])
