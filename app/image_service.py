"""Image validation, normalization, rotation, and quality check for ID card uploads."""

from __future__ import annotations

import io
from dataclasses import dataclass
from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

SUPPORTED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
MAX_UPLOAD_BYTES = 12 * 1024 * 1024  # 12 MB
MAX_DIMENSION = 2048


class ImageInputError(Exception):
    """Raised when an uploaded file is not a valid, readable image."""


@dataclass(frozen=True, slots=True)
class PreparedImage:
    """Normalized image ready for AI extraction."""

    data: bytes
    mime_type: str
    width: int
    height: int
    blur_score: float
    is_blurry: bool


def prepare_id_image(raw_bytes: bytes, rotation_degrees: int = 0) -> PreparedImage:
    """Validate, apply EXIF orientation + optional rotation, resize, and compute blur score."""
    if not raw_bytes:
        raise ImageInputError("Uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ImageInputError("Image exceeds the 12 MB upload limit.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            if img_format not in SUPPORTED_FORMATS:
                raise ImageInputError(
                    "Unsupported image format. Please upload a JPG, PNG, or WEBP image."
                )
            # Apply EXIF orientation automatically
            oriented = ImageOps.exif_transpose(img)
            rgb_image = oriented.convert("RGB")
    except ImageInputError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageInputError("The uploaded file could not be read as a valid image.") from exc

    if rotation_degrees in {90, 180, 270}:
        # Rotate clockwise by rotation_degrees
        rgb_image = rgb_image.rotate(-rotation_degrees, expand=True)

    if max(rgb_image.size) > MAX_DIMENSION:
        rgb_image.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.Resampling.LANCZOS)

    # Calculate blur score using edge variance
    gray = rgb_image.convert("L")
    if max(gray.size) > 512:
        gray.thumbnail((512, 512), Image.Resampling.LANCZOS)
    edges = gray.filter(ImageFilter.FIND_EDGES)
    blur_score = round(float(ImageStat.Stat(edges).var[0]), 2)

    output = io.BytesIO()
    rgb_image.save(output, format="JPEG", quality=90, optimize=True)

    return PreparedImage(
        data=output.getvalue(),
        mime_type="image/jpeg",
        width=rgb_image.width,
        height=rgb_image.height,
        blur_score=blur_score,
        is_blurry=blur_score < 28.0,
    )
