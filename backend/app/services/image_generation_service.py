
import os
import uuid
from pathlib import Path

from app.database import get_connection
from app.integrations.image_providers.provider_factory import (
    get_image_provider,
)


MIME_EXTENSIONS = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
}


def generate_character_image(project_id: str, asset_id: str):

    # 1. Fetch asset
    with get_connection() as conn:
        asset = conn.execute(
            """
            SELECT *
            FROM visual_assets
            WHERE id = ? AND project_id = ?
            """,
            (asset_id, project_id),
        ).fetchone()

    if asset is None:
        raise ValueError("Visual asset not found.")

    asset = dict(asset)

    if asset["asset_type"] != "character_reference":
        raise ValueError("This asset is not a character reference.")

    if not asset["prompt"]:
        raise ValueError("Asset prompt is empty.")

    # 2. Initialize provider
    provider_name = os.getenv(
        "IMAGE_PROVIDER", "cloudflare"
    ).strip().lower()

    provider = get_image_provider()

    output_dir = Path(
        os.getenv("IMAGE_OUTPUT_DIR", "storage/generated")
    )

    character_dir = (
        output_dir / "characters" / project_id
    )

    character_dir.mkdir(parents=True, exist_ok=True)

    # Generate to a temporary file first.
    temp_path = character_dir / (
        f"{asset['character_id']}_{uuid.uuid4().hex}.tmp"
    )

    # 3. Mark asset as generating
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE visual_assets
            SET status = ?, provider = ?
            WHERE id = ? AND project_id = ?
            """,
            (
                "generating",
                provider_name,
                asset_id,
                project_id,
            ),
        )

    try:
        # 4. Generate image
        result = provider.generate(
            prompt=asset["prompt"],
            output_path=temp_path,
            aspect_ratio="3:2",
        )

        mime_type = result.mime_type.lower().split(";")[0].strip()

        extension = MIME_EXTENSIONS.get(mime_type)

        if extension is None:
            raise ValueError(
                f"Unsupported generated image format: {mime_type}"
            )

        generated_temp_path = Path(result.file_path)

        if not generated_temp_path.is_file():
            raise RuntimeError(
                "Provider reported success but image file is missing."
            )

        if generated_temp_path.stat().st_size == 0:
            raise RuntimeError("Generated image file is empty.")

        # 5. Move to correct extension
        final_path = character_dir / (
            f"{asset['character_id']}{extension}"
        )

        generated_temp_path.replace(final_path)

        # 6. Update database
        with get_connection() as conn:
            conn.execute(
                """
                UPDATE visual_assets
                SET status = ?,
                    provider = ?,
                    file_path = ?
                WHERE id = ? AND project_id = ?
                """,
                (
                    "completed",
                    result.provider,
                    str(final_path),
                    asset_id,
                    project_id,
                ),
            )

        return {
            "asset_id": asset_id,
            "character_id": asset["character_id"],
            "status": "completed",
            "provider": result.provider,
            "file_path": str(final_path),
            "mime_type": mime_type,
            "file_size_bytes": final_path.stat().st_size,
        }

    except Exception:
        temp_path.unlink(missing_ok=True)

        with get_connection() as conn:
            conn.execute(
                """
                UPDATE visual_assets
                SET status = ?
                WHERE id = ? AND project_id = ?
                """,
                ("failed", asset_id, project_id),
            )

        raise
