"""PDF extractor combining PyMuPDF page rendering/inspection with Docling layout parsing."""

from __future__ import annotations

import importlib.util
import io
import logging
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any

import fitz

if TYPE_CHECKING:
    from docling_core.types.doc import DoclingDocument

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
from acadmess.ingestion.renderer import render_pdf_bytes_to_images

logger = logging.getLogger(__name__)
PDF_MIME_TYPE = "application/pdf"


def is_docling_available() -> bool:
    """Return True when the optional Docling deep-extraction package is installed."""
    return importlib.util.find_spec("docling") is not None


def _bbox_to_top_left_dict(bbox: Any, page_height: float) -> dict[str, float] | None:
    """Convert a Docling BoundingBox to normalized top-left PDF points."""
    if bbox is None:
        return None
    from docling_core.types.doc import CoordOrigin

    if getattr(bbox, "coord_origin", None) == CoordOrigin.BOTTOMLEFT:
        top_left = bbox.to_top_left_origin(page_height=page_height)
    else:
        top_left = bbox
    return {
        "x0": round(float(top_left.l), 2),
        "y0": round(float(top_left.t), 2),
        "x1": round(float(top_left.r), 2),
        "y1": round(float(top_left.b), 2),
    }


def _crop_pdf_region(fitz_page: fitz.Page, bbox_dict: dict[str, float]) -> bytes | None:
    """Crop a region from a PyMuPDF page at 200 DPI as PNG bytes."""
    rect = fitz.Rect(bbox_dict["x0"], bbox_dict["y0"], bbox_dict["x1"], bbox_dict["y1"])
    rect = rect & fitz_page.rect
    if rect.is_empty or rect.width < 4 or rect.height < 4:
        return None
    pix = fitz_page.get_pixmap(clip=rect, dpi=200, alpha=False)
    return pix.tobytes("png")


class PdfParser:
    """Extracts structured text, tables, visuals, and rendered images from PDFs."""

    def __init__(
        self,
        *,
        converter: Any | None = None,
        use_docling: bool = True,
        max_pages: int = 1000,
    ) -> None:
        self._converter = converter
        self._converter_no_ocr: Any | None = None
        self._converter_ocr: Any | None = None
        self._docling_lock = threading.Lock()
        self.use_docling = use_docling
        self.max_pages = max_pages

    def _get_converter(self, *, do_ocr: bool = True) -> Any:
        if self._converter is not None:
            return self._converter
        cached = self._converter_ocr if do_ocr else self._converter_no_ocr
        if cached is None:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption

            pipeline_opts = PdfPipelineOptions(
                do_table_structure=True,
                do_ocr=do_ocr,
                generate_picture_images=False,
                ocr_options=RapidOcrOptions(backend="onnxruntime"),
            )
            cached = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_opts)}
            )
            if do_ocr:
                self._converter_ocr = cached
            else:
                self._converter_no_ocr = cached
        return cached

    def parse(
        self,
        file_path: Path,
        *,
        title: str | None = None,
        render_pages: bool = True,
        parse_images: bool = True,
        deep_extraction: bool = False,
    ) -> ExtractedDocument:
        return self.parse_bytes(
            file_path.read_bytes(),
            title=title or file_path.stem,
            source_mime_type=PDF_MIME_TYPE,
            render_pages=render_pages,
            parse_images=parse_images,
            deep_extraction=deep_extraction,
            source_name=file_path.name,
        )

    def parse_bytes(
        self,
        pdf_bytes: bytes,
        *,
        title: str,
        source_mime_type: str = PDF_MIME_TYPE,
        render_pages: bool = True,
        parse_images: bool = True,
        deep_extraction: bool = False,
        source_name: str = "document.pdf",
    ) -> ExtractedDocument:
        fitz_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        try:
            if fitz_doc.needs_pass:
                raise ValueError("Encrypted PDFs are not supported.")
            if len(fitz_doc) > self.max_pages:
                raise ValueError(f"PDF exceeds the {self.max_pages}-page processing limit.")

            page_precheck: list[dict[str, Any]] = []
            any_scanned = False
            for fitz_page in fitz_doc:
                pymupdf_text = normalize_whitespace(fitz_page.get_text("text"))
                drawings = fitz_page.get_drawings()
                drawing_count = len(drawings)
                drawing_item_count = sum(len(d.get("items", ())) for d in drawings)
                embedded_img_count = len(fitz_page.get_images(full=True))
                scanned_like = len(pymupdf_text) < 25 and (
                    embedded_img_count > 0 or drawing_item_count > 0
                )
                any_scanned = any_scanned or scanned_like
                page_precheck.append(
                    {
                        "pymupdf_text": pymupdf_text,
                        "drawing_count": drawing_count,
                        "drawing_item_count": drawing_item_count,
                        "embedded_img_count": embedded_img_count,
                        "scanned_like": scanned_like,
                    }
                )

            effective_render = render_pages and parse_images
            rendered_images = (
                render_pdf_bytes_to_images(pdf_bytes) if effective_render else []
            )
            should_run_docling = self.use_docling and (
                deep_extraction or (parse_images and any_scanned)
            )
            docling_doc = (
                self._run_docling(
                    pdf_bytes, source_name, do_ocr=(parse_images and any_scanned)
                )
                if should_run_docling
                else None
            )
            return self._build_extracted_document(
                fitz_doc=fitz_doc,
                docling_doc=docling_doc,
                rendered_images=rendered_images,
                title=title,
                source_mime_type=source_mime_type,
                parse_images=parse_images,
                page_precheck=page_precheck,
            )
        finally:
            fitz_doc.close()

    def _run_docling(
        self, pdf_bytes: bytes, source_name: str, *, do_ocr: bool = False
    ) -> DoclingDocument | None:
        if not self.use_docling:
            return None
        try:
            from docling.datamodel.base_models import DocumentStream

            converter = self._get_converter(do_ocr=do_ocr)
            stream = DocumentStream(name=source_name, stream=io.BytesIO(pdf_bytes))
            with self._docling_lock:
                result = converter.convert(stream)
            return result.document
        except Exception as exc:
            logger.warning("Docling conversion failed; falling back to PyMuPDF: %s", exc)
            return None

    def _build_extracted_document(
        self,
        *,
        fitz_doc: fitz.Document,
        docling_doc: DoclingDocument | None,
        rendered_images: list[bytes],
        title: str,
        source_mime_type: str,
        parse_images: bool = True,
        page_precheck: list[dict[str, Any]] | None = None,
    ) -> ExtractedDocument:
        page_count = len(fitz_doc)
        per_page_md: dict[int, list[str]] = {p: [] for p in range(1, page_count + 1)}
        per_page_raw: dict[int, list[str]] = {p: [] for p in range(1, page_count + 1)}
        per_page_titles: dict[int, str] = {}
        per_page_tables: dict[int, list[ExtractedTable]] = {p: [] for p in range(1, page_count + 1)}
        per_page_assets: dict[int, list[ExtractedAsset]] = {p: [] for p in range(1, page_count + 1)}
        per_page_equations: dict[int, bool] = {p: False for p in range(1, page_count + 1)}

        if docling_doc is not None:
            from docling_core.types.doc import (
                DocItemLabel,
                PictureItem,
                SectionHeaderItem,
                TableItem,
                TextItem,
            )

            for item, _level in docling_doc.iterate_items():
                prov_list = getattr(item, "prov", None) or []
                if not prov_list:
                    continue
                prov = prov_list[0]
                page_no = int(prov.page_no)
                if page_no < 1 or page_no > page_count:
                    continue
                fitz_page = fitz_doc[page_no - 1]
                page_h = float(fitz_page.rect.height)
                bbox_dict = _bbox_to_top_left_dict(getattr(prov, "bbox", None), page_h)

                if isinstance(item, SectionHeaderItem):
                    heading = normalize_whitespace(item.text)
                    if heading:
                        per_page_titles.setdefault(page_no, heading)
                        per_page_md[page_no].append(f"## {heading}")
                        per_page_raw[page_no].append(heading)
                elif isinstance(item, TableItem):
                    df = item.export_to_dataframe(doc=docling_doc)
                    headers = [str(c) for c in df.columns.tolist()]
                    rows = [[str(v) for v in row] for row in df.values.tolist()]
                    md_table = table_to_markdown(headers, rows)
                    caption = per_page_titles.get(page_no)
                    tbl_idx = len(per_page_tables[page_no])
                    per_page_tables[page_no].append(
                        ExtractedTable(
                            table_index=tbl_idx,
                            caption=caption,
                            headers=headers,
                            rows=rows,
                            markdown_table=md_table,
                            summary_text=build_table_summary(caption, headers, rows),
                        )
                    )
                    if md_table:
                        per_page_md[page_no].append(md_table)
                        per_page_raw[page_no].append(md_table)
                elif isinstance(item, PictureItem):
                    if parse_images and bbox_dict:
                        crop_bytes = _crop_pdf_region(fitz_page, bbox_dict)
                        if crop_bytes is not None:
                            per_page_assets[page_no].append(
                                ExtractedAsset(
                                    asset_index=len(per_page_assets[page_no]),
                                    asset_type="diagram",
                                    title=per_page_titles.get(page_no),
                                    image_bytes=crop_bytes,
                                    image_ext="png",
                                    bbox_json=bbox_dict,
                                    confidence="unverified",
                                )
                            )
                elif isinstance(item, TextItem):
                    label = getattr(item, "label", None)
                    text = normalize_whitespace(item.text)
                    if label == DocItemLabel.FORMULA:
                        per_page_equations[page_no] = True
                        if parse_images and bbox_dict:
                            crop_bytes = _crop_pdf_region(fitz_page, bbox_dict)
                            if crop_bytes is not None:
                                per_page_assets[page_no].append(
                                    ExtractedAsset(
                                        asset_index=len(per_page_assets[page_no]),
                                        asset_type="equation",
                                        title=per_page_titles.get(page_no),
                                        extracted_latex=text or None,
                                        image_bytes=crop_bytes,
                                        image_ext="png",
                                        bbox_json=bbox_dict,
                                        confidence="unverified",
                                    )
                                )
                        if text:
                            per_page_md[page_no].append(f"$$\n{text}\n$$")
                            per_page_raw[page_no].append(text)
                    elif text:
                        per_page_md[page_no].append(text)
                        per_page_raw[page_no].append(text)

        pages: list[ExtractedPage] = []
        for idx in range(page_count):
            page_no = idx + 1
            if page_precheck is not None and idx < len(page_precheck):
                info = page_precheck[idx]
                pymupdf_text = info["pymupdf_text"]
                drawing_count = info["drawing_count"]
                drawing_item_count = info["drawing_item_count"]
                embedded_img_count = info["embedded_img_count"]
                scanned_like = info["scanned_like"]
            else:
                fitz_page = fitz_doc[idx]
                pymupdf_text = normalize_whitespace(fitz_page.get_text("text"))
                drawings = fitz_page.get_drawings()
                drawing_count = len(drawings)
                drawing_item_count = sum(len(d.get("items", ())) for d in drawings)
                embedded_img_count = len(fitz_page.get_images(full=True))
                scanned_like = len(pymupdf_text) < 25 and (
                    embedded_img_count > 0 or drawing_item_count > 0
                )

            raw_text = "\n\n".join(per_page_raw[page_no]).strip() or pymupdf_text
            clean_md = "\n\n".join(per_page_md[page_no]).strip() or pymupdf_text

            slide_title = per_page_titles.get(page_no)
            if not slide_title and raw_text:
                first_line = raw_text.splitlines()[0].strip()
                if 2 <= len(first_line) <= 140:
                    slide_title = first_line

            tables = per_page_tables[page_no]
            assets = per_page_assets[page_no] if parse_images else []
            has_equations = per_page_equations[page_no]
            has_tables = len(tables) > 0
            has_vector_diagram = drawing_item_count >= 15
            has_visuals = (
                parse_images
                and (len(assets) > 0 or embedded_img_count > 0 or has_vector_diagram)
            )

            visual_score = (
                len(assets) + (1 if has_vector_diagram else 0) + (1 if has_equations else 0)
            )
            complexity = (
                "high"
                if visual_score >= 2 or scanned_like
                else ("medium" if visual_score == 1 or has_tables else "low")
            )

            pages.append(
                ExtractedPage(
                    page_number=page_no,
                    slide_title=slide_title,
                    section_heading=slide_title,
                    raw_text=raw_text,
                    clean_markdown=clean_md,
                    rendered_image_bytes=(
                        rendered_images[idx] if idx < len(rendered_images) else None
                    ),
                    rendered_image_ext="webp",
                    has_visuals=has_visuals,
                    has_tables=has_tables,
                    has_equations=has_equations,
                    visual_complexity=complexity,
                    tables=tables,
                    assets=assets,
                    metadata_json={
                        "drawing_count": drawing_count,
                        "embedded_image_count": embedded_img_count,
                        "scanned_like": scanned_like,
                        "docling_used": docling_doc is not None,
                    },
                )
            )

        return ExtractedDocument(
            title=title,
            source_mime_type=source_mime_type,
            pages=pages,
            metadata_json={
                "parser": "docling+pymupdf" if docling_doc is not None else "pymupdf-fallback"
            },
        )
