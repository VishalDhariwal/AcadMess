"""Standalone image parser (.png, .jpg, .jpeg, .webp) for Quick Upload and Subjects."""

import io
from pathlib import Path

from PIL import Image as PILImage
from PIL import UnidentifiedImageError

from acadmess.ingestion.models import ExtractedAsset, ExtractedDocument, ExtractedPage

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
_MAX_IMAGE_PIXELS = 40_000_000


class ImageParser:
    """Validates and normalizes uploaded image files into an ExtractedDocument."""

    def parse(
        self,
        file_path: Path,
        *,
        title: str | None = None,
        parse_images: bool = True,
    ) -> ExtractedDocument:
        ext = file_path.suffix.lower()
        if ext not in IMAGE_EXTENSIONS:
            raise ValueError(f"Unsupported image extension {ext!r}.")

        doc_title = title or file_path.stem
        prev_max = PILImage.MAX_IMAGE_PIXELS
        PILImage.MAX_IMAGE_PIXELS = _MAX_IMAGE_PIXELS
        try:
            with PILImage.open(file_path) as probe:
                probe.verify()
            with PILImage.open(file_path) as img:
                width, height = img.size
                fmt = (img.format or ext.lstrip(".")).lower()
                buf = io.BytesIO()
                if img.mode not in {"RGB", "RGBA"}:
                    img = img.convert("RGB")
                img.save(buf, format="WEBP", quality=88)
                webp_bytes = buf.getvalue()
        except (UnidentifiedImageError, OSError, PILImage.DecompressionBombError) as exc:
            raise ValueError(f"Invalid or corrupted image file: {exc}") from exc
        finally:
            PILImage.MAX_IMAGE_PIXELS = prev_max

        mime_map = {
            "png": "image/png",
            "jpeg": "image/jpeg",
            "jpg": "image/jpeg",
            "webp": "image/webp",
        }
        source_mime = mime_map.get(fmt, "image/png")

        assets: list[ExtractedAsset] = []
        if parse_images:
            assets.append(
                ExtractedAsset(
                    asset_index=0,
                    asset_type="figure",
                    title=doc_title,
                    description=f"Uploaded image ({width}x{height})",
                    image_bytes=webp_bytes,
                    image_ext="webp",
                )
            )

        page = ExtractedPage(
            page_number=1,
            slide_title=doc_title,
            raw_text="",
            clean_markdown=f"![{doc_title}](image)\n\n*Uploaded image ({width}x{height})*",
            rendered_image_bytes=webp_bytes if parse_images else None,
            rendered_image_ext="webp",
            has_visuals=True,
            visual_complexity="high",
            assets=assets,
            metadata_json={"source_format": fmt, "width": width, "height": height},
        )
        return ExtractedDocument(
            title=doc_title,
            source_mime_type=source_mime,
            pages=[page],
            metadata_json={"source_format": fmt, "width": width, "height": height},
        )
