
import os
import uuid
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.database import get_connection


MAX_IMAGE_SIZE = 20 * 1024 * 1024  # 20 MB

ALLOWED_FORMATS = {
    "PNG": ".png",
    "JPEG": ".jpg",
    "WEBP": ".webp",
}


def import_character_image(
    project_id: str,
    asset_id: str,
    uploaded_file,
):
    # Verify the asset exists
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM visual_assets
            WHERE id = ? AND project_id = ?
            """,
            (asset_id, project_id),
        ).fetchone()

    if row is None:
        raise ValueError("Visual asset not found.")

    asset = dict(row)

    if asset["asset_type"] != "character_reference":
        raise ValueError(
            "This asset is not a character reference."
        )

    content = uploaded_file.file.read()

    if not content:
        raise ValueError("Uploaded image is empty.")

    if len(content) > MAX_IMAGE_SIZE:
        raise ValueError("Image exceeds the 20 MB limit.")

    try:
        from io import BytesIO

        image = Image.open(BytesIO(content))
        image.verify()

        # Reopen after verify to inspect the actual format.
        image = Image.open(BytesIO(content))

    except (UnidentifiedImageError, OSError):
        raise ValueError("Uploaded file is not a valid image.")

    image_format = image.format

    if image_format not in ALLOWED_FORMATS:
        raise ValueError(
            "Only PNG, JPEG and WEBP images are supported."
        )

    extension = ALLOWED_FORMATS[image_format]

    output_dir = (
        Path(os.getenv("IMAGE_OUTPUT_DIR", "storage/generated"))
        / "characters"
        / project_id
    )

    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"{asset_id}{extension}"
    temporary_path = output_path.with_name(
        f"{asset_id}.{uuid.uuid4().hex}.tmp"
    )

    try:
        temporary_path.write_bytes(content)
        temporary_path.replace(output_path)

        with get_connection() as conn:
            conn.execute(
                """
                UPDATE visual_assets
                SET file_path = ?,
                    provider = ?,
                    status = ?
                WHERE id = ? AND project_id = ?
                """,
                (
                    str(output_path),
                    "manual",
                    "completed",
                    asset_id,
                    project_id,
                ),
            )

    except Exception:
        temporary_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)
        raise

    return {
        "asset_id": asset_id,
        "character_id": asset["character_id"],
        "asset_name": asset["asset_name"],
        "provider": "manual",
        "status": "completed",
        "file_path": str(output_path),
        "mime_type": {
            "PNG": "image/png",
            "JPEG": "image/jpeg",
            "WEBP": "image/webp",
        }[image_format],
        "width": image.width,
        "height": image.height,
    }
