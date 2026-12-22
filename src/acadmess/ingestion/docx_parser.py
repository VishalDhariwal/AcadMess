"""Word (.docx) extractor using LibreOffice->PDF rendering with python-docx fallback."""

from pathlib import Path
from typing import Protocol

import docx

from acadmess.ingestion.formatting import (
    build_table_summary,
    normalize_whitespace,
    table_to_markdown,
)
from acadmess.ingestion.models import ExtractedDocument, ExtractedPage, ExtractedTable
from acadmess.ingestion.renderer import DocumentRenderer, RenderError

DOCX_MIME_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)


class PdfBytesParser(Protocol):
    """Protocol satisfied by PdfParser for parsing LibreOffice-converted PDFs."""

    def parse_bytes(
        self,
        pdf_bytes: bytes,
        *,
        title: str,
        source_mime_type: str,
        render_pages: bool = True,
        parse_images: bool = True,
        deep_extraction: bool = False,
    ) -> ExtractedDocument:
        """Parse PDF bytes into an ExtractedDocument."""
        ...


class DocxParser:
    """Parses .docx documents via LibreOffice+PdfParser or native python-docx fallback."""

    def __init__(
        self,
        pdf_parser: PdfBytesParser,
        renderer: DocumentRenderer | None = None,
    ) -> None:
        self.pdf_parser = pdf_parser
        self.renderer = renderer

    def parse(
        self,
        file_path: Path,
        *,
        title: str | None = None,
        render_pages: bool = True,
        strict_render: bool = False,
        parse_images: bool = True,
        deep_extraction: bool = False,
    ) -> ExtractedDocument:
        doc_title = title or file_path.stem
        render_warning: str | None = None

        if render_pages and parse_images and deep_extraction and self.renderer is not None:
            try:
                pdf_bytes = self.renderer.convert_to_pdf(file_path)
                extracted = self.pdf_parser.parse_bytes(
                    pdf_bytes,
                    title=doc_title,
                    source_mime_type=DOCX_MIME_TYPE,
                    render_pages=True,
                    parse_images=True,
                    deep_extraction=True,
                )
                extracted.metadata_json["parser"] = "libreoffice+pdf"
                return extracted
            except RenderError as exc:
                if strict_render:
                    raise
                render_warning = str(exc)

        return self._parse_native_docx(
            file_path, title=doc_title, render_warning=render_warning
        )

    def _parse_native_docx(
        self,
        file_path: Path,
        *,
        title: str,
        render_warning: str | None = None,
    ) -> ExtractedDocument:
        word_doc = docx.Document(str(file_path))
        md_blocks: list[str] = []
        raw_blocks: list[str] = []
        first_heading: str | None = None

        for para in word_doc.paragraphs:
            text = normalize_whitespace(para.text)
            if not text:
                continue
            raw_blocks.append(text)
            style_name = (para.style.name if para.style else "") or ""
            if style_name.startswith("Heading"):
                digits = "".join(ch for ch in style_name if ch.isdigit())
                level = min(max(int(digits) if digits else 1, 1), 4)
                md_blocks.append(f"{'#' * level} {text}")
                if first_heading is None:
                    first_heading = text
            else:
                md_blocks.append(text)

        tables: list[ExtractedTable] = []
        for idx, tbl in enumerate(word_doc.tables):
            rows_raw = [
                [normalize_whitespace(cell.text) for cell in row.cells]
                for row in tbl.rows
            ]
            if not rows_raw:
                continue
            headers = rows_raw[0]
            body = rows_raw[1:] if len(rows_raw) > 1 else []
            md_table = table_to_markdown(headers, body)
            tables.append(
                ExtractedTable(
                    table_index=idx,
                    caption=first_heading,
                    headers=headers,
                    rows=body,
                    markdown_table=md_table,
                    summary_text=build_table_summary(first_heading, headers, body),
                )
            )
            if md_table:
                md_blocks.append(md_table)
                raw_blocks.append(md_table)

        page = ExtractedPage(
            page_number=1,
            slide_title=first_heading or title,
            section_heading=first_heading,
            raw_text="\n\n".join(raw_blocks).strip(),
            clean_markdown="\n\n".join(md_blocks).strip(),
            has_tables=len(tables) > 0,
            visual_complexity="medium" if tables else "low",
            tables=tables,
            metadata_json={"slide_rendered": False},
        )
        metadata: dict[str, object] = {"parser": "python-docx-fallback"}
        if render_warning:
            metadata["render_warning"] = render_warning

        return ExtractedDocument(
            title=title,
            source_mime_type=DOCX_MIME_TYPE,
            pages=[page],
            metadata_json=metadata,
        )
