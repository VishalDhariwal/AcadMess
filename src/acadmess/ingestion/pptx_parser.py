"""Native PowerPoint (.pptx) structured extractor paired with slide image rendering."""

from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.shapes.base import BaseShape
from pptx.shapes.group import GroupShape

from acadmess.ingestion.formatting import (
    build_table_summary,
    normalize_whitespace,
    table_to_markdown,
)
from acadmess.ingestion.models import (
    ExtractedAsset,
    ExtractedDocument,
    ExtractedPage,
    ExtractedTable,
)
from acadmess.ingestion.renderer import DocumentRenderer, RenderError

PPTX_MIME_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _iter_shapes_in_reading_order(shapes: Any) -> list[BaseShape]:
    """Flatten grouped shapes and sort roughly top-to-bottom, left-to-right."""
    ordered = sorted(shapes, key=lambda s: (getattr(s, "top", 0) or 0, getattr(s, "left", 0) or 0))
    flat: list[BaseShape] = []
    for shape in ordered:
        if isinstance(shape, GroupShape) or shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            flat.extend(_iter_shapes_in_reading_order(shape.shapes))
        else:
            flat.append(shape)
    return flat


def _extract_text_frame_markdown(shape: BaseShape, *, is_title: bool) -> str:
    """Format a shape's text frame paragraphs into clean Markdown."""
    lines: list[str] = []
    for para in shape.text_frame.paragraphs:
        text = normalize_whitespace(para.text)
        if not text:
            continue
        if is_title and not lines:
            lines.append(f"# {text}")
        elif para.level > 0:
            indent = "  " * para.level
            lines.append(f"{indent}- {text}")
        else:
            lines.append(text)
    return "\n".join(lines)


def _shape_bbox_dict(shape: BaseShape, slide_width: int, slide_height: int) -> dict[str, float]:
    """Return normalized [0..1] slide coordinates for a PowerPoint shape."""
    w = max(slide_width, 1)
    h = max(slide_height, 1)
    left = (shape.left or 0) / w
    top = (shape.top or 0) / h
    width = (shape.width or 0) / w
    height = (shape.height or 0) / h
    return {
        "x0": round(left, 4),
        "y0": round(top, 4),
        "x1": round(left + width, 4),
        "y1": round(top + height, 4),
    }


def _slide_has_office_math(slide: Any) -> bool:
    """Detect native Office MathML (OMML) inside slide XML."""
    xml_str = slide._element.xml
    return ("oMath" in xml_str) or ("a14:m" in xml_str)


class PptxParser:
    """Parses .pptx decks natively via python-pptx and renders slides via LibreOffice."""

    def __init__(self, renderer: DocumentRenderer | None = None, *, max_pages: int = 1000) -> None:
        self.renderer = renderer
        self.max_pages = max_pages

    def parse(
        self,
        file_path: Path,
        *,
        title: str | None = None,
        render_slides: bool = True,
        strict_render: bool = False,
        parse_images: bool = True,
    ) -> ExtractedDocument:
        prs = Presentation(str(file_path))
        if len(prs.slides) > self.max_pages:
            raise ValueError(f"Presentation exceeds the {self.max_pages}-slide processing limit.")
        slide_width = int(prs.slide_width or 1)
        slide_height = int(prs.slide_height or 1)

        rendered_images: list[bytes] = []
        render_warning: str | None = None
        if render_slides and parse_images and self.renderer is not None:
            try:
                pdf_bytes = self.renderer.convert_to_pdf(file_path)
                rendered_images = self.renderer.render_pdf_pages(pdf_bytes)
            except RenderError as exc:
                if strict_render:
                    raise
                render_warning = str(exc)

        pages: list[ExtractedPage] = []
        for idx, slide in enumerate(prs.slides, start=1):
            title_shape = slide.shapes.title
            slide_title = (
                normalize_whitespace(title_shape.text)
                if title_shape and title_shape.has_text_frame
                else None
            ) or None

            md_blocks: list[str] = []
            raw_blocks: list[str] = []
            tables: list[ExtractedTable] = []
            assets: list[ExtractedAsset] = []
            diagram_shape_count = 0

            for shape in _iter_shapes_in_reading_order(slide.shapes):
                is_title = title_shape is not None and shape.shape_id == title_shape.shape_id

                if shape.has_text_frame:
                    raw = normalize_whitespace(shape.text_frame.text)
                    if raw:
                        raw_blocks.append(raw)
                        md_blocks.append(_extract_text_frame_markdown(shape, is_title=is_title))

                if shape.has_table:
                    raw_rows = [
                        [normalize_whitespace(cell.text) for cell in row.cells]
                        for row in shape.table.rows
                    ]
                    headers = raw_rows[0] if raw_rows else []
                    body_rows = raw_rows[1:] if len(raw_rows) > 1 else []
                    md_table = table_to_markdown(headers, body_rows)
                    tables.append(
                        ExtractedTable(
                            table_index=len(tables),
                            caption=slide_title,
                            headers=headers,
                            rows=body_rows,
                            markdown_table=md_table,
                            summary_text=build_table_summary(slide_title, headers, body_rows),
                        )
                    )
                    if md_table:
                        md_blocks.append(md_table)
                        raw_blocks.append(md_table)

                if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    if parse_images:
                        img = shape.image
                        ext = img.ext.lower() if img.ext else "png"
                        assets.append(
                            ExtractedAsset(
                                asset_index=len(assets),
                                asset_type="image",
                                title=slide_title,
                                description="",
                                image_bytes=img.blob,
                                image_ext=ext,
                                bbox_json=_shape_bbox_dict(shape, slide_width, slide_height),
                                confidence="unverified",
                            )
                        )
                elif shape.has_chart or shape.shape_type in (
                    MSO_SHAPE_TYPE.CHART,
                    MSO_SHAPE_TYPE.EMBEDDED_OLE_OBJECT,
                    MSO_SHAPE_TYPE.LINKED_OLE_OBJECT,
                ):
                    diagram_shape_count += 1
                elif shape.shape_type == MSO_SHAPE_TYPE.LINE:
                    diagram_shape_count += 1

            speaker_notes: str | None = None
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
                notes_text = normalize_whitespace(slide.notes_slide.notes_text_frame.text)
                if notes_text:
                    speaker_notes = notes_text

            if not slide_title and raw_blocks:
                first_line = raw_blocks[0].splitlines()[0].strip()
                if 2 <= len(first_line) <= 140:
                    slide_title = first_line

            has_equations = _slide_has_office_math(slide)
            has_tables = len(tables) > 0
            has_visuals = len(assets) > 0 or diagram_shape_count > 0
            visual_score = len(assets) + diagram_shape_count + (1 if has_equations else 0)
            if visual_score >= 2:
                complexity = "high"
            elif visual_score == 1 or has_tables:
                complexity = "medium"
            else:
                complexity = "low"

            rendered_bytes = rendered_images[idx - 1] if idx - 1 < len(rendered_images) else None

            pages.append(
                ExtractedPage(
                    page_number=idx,
                    slide_title=slide_title,
                    section_heading=slide_title,
                    raw_text="\n\n".join(raw_blocks).strip(),
                    clean_markdown="\n\n".join(md_blocks).strip(),
                    speaker_notes=speaker_notes,
                    rendered_image_bytes=rendered_bytes,
                    rendered_image_ext="webp",
                    has_visuals=has_visuals,
                    has_tables=has_tables,
                    has_equations=has_equations,
                    visual_complexity=complexity,
                    tables=tables,
                    assets=assets,
                    metadata_json={
                        "diagram_shape_count": diagram_shape_count,
                        "slide_rendered": rendered_bytes is not None,
                    },
                )
            )

        doc_metadata: dict[str, Any] = {"parser": "python-pptx"}
        if render_warning:
            doc_metadata["render_warning"] = render_warning

        return ExtractedDocument(
            title=title or file_path.stem,
            source_mime_type=PPTX_MIME_TYPE,
            pages=pages,
            metadata_json=doc_metadata,
        )
