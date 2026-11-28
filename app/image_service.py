"""Image and PDF validation, normalization, rotation, and quality check for ID card uploads.

Supports:
- JPG, PNG, WEBP images (single card side or combined Front + Back in one image)
- PDF documents (1-page or multi-page PDFs; automatically stitches pages 1 and 2 vertically so Front + Back PDF scans work seamlessly!)
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

SUPPORTED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
MAX_UPLOAD_BYTES = 16 * 1024 * 1024  # 16 MB
MAX_DIMENSION = 2200


class ImageInputError(Exception):
    """Raised when an uploaded file is not a valid, readable image or PDF."""


@dataclass(frozen=True, slots=True)
class PreparedImage:
    """Normalized image ready for AI or local OCR extraction."""

    data: bytes
    mime_type: str
    width: int
    height: int
    blur_score: float
    is_blurry: bool
    page_count: int = 1


def _render_pdf_to_pil(pdf_bytes: bytes) -> tuple[Image.Image, int]:
    """Render up to the first 2 pages of a PDF into a single RGB PIL Image."""
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise ImageInputError("PDF support requires pypdfium2.") from exc

    try:
        doc = pdfium.PdfDocument(pdf_bytes)
        n_pages = len(doc)
        if n_pages < 1:
            raise ImageInputError("Uploaded PDF has no pages.")

        pages_to_render = min(2, n_pages)
        pil_pages: list[Image.Image] = []
        for idx in range(pages_to_render):
            page = doc[idx]
            bitmap = page.render(scale=2.2)
            pil_pages.append(bitmap.to_pil().convert("RGB"))

        if len(pil_pages) == 1:
            return pil_pages[0], 1

        # Stitch page 1 (Front) and page 2 (Back) vertically into one composite image
        total_w = max(p.width for p in pil_pages)
        total_h = sum(p.height for p in pil_pages) + 20
        combined = Image.new("RGB", (total_w, total_h), color=(255, 255, 255))
        y_offset = 0
        for p in pil_pages:
            combined.paste(p, (0, y_offset))
            y_offset += p.height + 20
        return combined, n_pages
    except ImageInputError:
        raise
    except Exception as exc:
        raise ImageInputError(f"Could not read PDF file: {exc}") from exc


def prepare_id_image(raw_bytes: bytes, rotation_degrees: int = 0) -> PreparedImage:
    """Validate image or PDF, apply EXIF orientation + optional rotation, resize, and compute blur score."""
    if not raw_bytes:
        raise ImageInputError("Uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ImageInputError("File exceeds the 16 MB upload limit.")

    page_count = 1
    if raw_bytes[:4] == b"%PDF":
        rgb_image, page_count = _render_pdf_to_pil(raw_bytes)
    else:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img_format = (img.format or "").upper()
                if img_format not in SUPPORTED_FORMATS:
                    raise ImageInputError(
                        "Unsupported file format. Please upload a PNG, JPG, WEBP, or PDF file."
                    )
                oriented = ImageOps.exif_transpose(img)
                rgb_image = oriented.convert("RGB")
        except ImageInputError:
            raise
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise ImageInputError("The uploaded file could not be read as a valid image or PDF.") from exc

    if rotation_degrees in {90, 180, 270}:
        rgb_image = rgb_image.rotate(-rotation_degrees, expand=True)

    if max(rgb_image.size) > MAX_DIMENSION:
        rgb_image.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.Resampling.LANCZOS)

    gray = rgb_image.convert("L")
    if max(gray.size) > 512:
        gray.thumbnail((512, 512), Image.Resampling.LANCZOS)
    edges = gray.filter(ImageFilter.FIND_EDGES)
    blur_score = round(float(ImageStat.Stat(edges).var[0]), 2)

    output = io.BytesIO()
    rgb_image.save(output, format="JPEG", quality=92, optimize=True)

    return PreparedImage(
        data=output.getvalue(),
        mime_type="image/jpeg",
        width=rgb_image.width,
        height=rgb_image.height,
        blur_score=blur_score,
        is_blurry=blur_score < 28.0,
        page_count=page_count,
    )
