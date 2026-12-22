"""Unit tests for Phase 1 PDF parser, DOCX parser, and IngestionService."""

import uuid
from pathlib import Path
from types import SimpleNamespace

import docx
import fitz
from docling_core.types.doc import (
    BoundingBox,
    CoordOrigin,
    DocItemLabel,
    DoclingDocument,
    GroupLabel,
    ProvenanceItem,
    TableData,
)
from pptx import Presentation

from acadmess.db.models import (
    Chunk,
    CourseUnit,
    Document,
    IngestionJob,
    Page,
    StructuredTable,
    Subject,
    VisualAsset,
)
from acadmess.ingestion.docx_parser import DocxParser
from acadmess.ingestion.pdf_parser import PdfParser
from acadmess.ingestion.pipeline import IngestionService
from acadmess.ingestion.pptx_parser import PptxParser
from acadmess.ingestion.renderer import RenderError
from acadmess.storage.local import LocalFilesystemStorage


def _make_sample_pdf(path: Path) -> Path:
    doc = fitz.open()
    p1 = doc.new_page(width=612, height=792)
    p1.insert_text((72, 90), "Lecture 2: N-gram Language Models", fontsize=16)
    p1.insert_text((72, 130), "Markov assumption approximates P(w_n | history).")

    p2 = doc.new_page(width=612, height=792)
    p2.insert_text((72, 90), "Perplexity Definition", fontsize=16)
    shape = p2.new_shape()
    for i in range(16):
        shape.draw_rect(fitz.Rect(72 + i * 5, 200, 120 + i * 5, 240))
    shape.finish(color=(0, 0, 1))
    shape.commit()
    doc.save(str(path))
    doc.close()
    return path


def test_pdf_parser_pymupdf_renders_webp_and_extracts_text(tmp_path: Path) -> None:
    pdf_path = _make_sample_pdf(tmp_path / "lecture2.pdf")
    parser = PdfParser(use_docling=False)
    extracted = parser.parse(pdf_path, render_pages=True)

    assert len(extracted.pages) == 2
    assert extracted.pages[0].rendered_image_bytes is not None
    assert extracted.pages[0].rendered_image_bytes[:4] == b"RIFF"
    assert "N-gram Language Models" in extracted.pages[0].raw_text
    assert extracted.pages[1].has_visuals is True


def test_pdf_parser_maps_docling_items_tables_pictures_and_formulas(tmp_path: Path) -> None:
    pdf_path = _make_sample_pdf(tmp_path / "docling_sample.pdf")

    dl_doc = DoclingDocument(name="docling_sample")
    prov_p1 = ProvenanceItem(
        page_no=1,
        bbox=BoundingBox(l=70, t=70, r=400, b=110, coord_origin=CoordOrigin.TOPLEFT),
        charspan=(0, 10),
    )
    dl_doc.add_heading(text="N-gram Overview", level=1, prov=prov_p1)
    dl_doc.add_text(
        label=DocItemLabel.FORMULA,
        text="P(w_1..n) = prod P(w_i | w_{i-1})",
        prov=ProvenanceItem(
            page_no=1,
            bbox=BoundingBox(l=70, t=120, r=350, b=160, coord_origin=CoordOrigin.TOPLEFT),
            charspan=(0, 10),
        ),
    )
    group = dl_doc.add_group(label=GroupLabel.SECTION)
    _ = group

    from docling_core.types.doc import TableCell

    t_data = TableData(
        num_rows=2,
        num_cols=2,
        table_cells=[
            TableCell(
                text="Model",
                row_span=1,
                col_span=1,
                start_row_offset_idx=0,
                end_row_offset_idx=1,
                start_col_offset_idx=0,
                end_col_offset_idx=1,
                column_header=True,
            ),
            TableCell(
                text="PPL",
                row_span=1,
                col_span=1,
                start_row_offset_idx=0,
                end_row_offset_idx=1,
                start_col_offset_idx=1,
                end_col_offset_idx=2,
                column_header=True,
            ),
            TableCell(
                text="Bigram",
                row_span=1,
                col_span=1,
                start_row_offset_idx=1,
                end_row_offset_idx=2,
                start_col_offset_idx=0,
                end_col_offset_idx=1,
            ),
            TableCell(
                text="120",
                row_span=1,
                col_span=1,
                start_row_offset_idx=1,
                end_row_offset_idx=2,
                start_col_offset_idx=1,
                end_col_offset_idx=2,
            ),
        ],
    )
    dl_doc.add_table(
        data=t_data,
        prov=ProvenanceItem(
            page_no=1,
            bbox=BoundingBox(l=70, t=200, r=300, b=280, coord_origin=CoordOrigin.TOPLEFT),
            charspan=(0, 0),
        ),
    )
    dl_doc.add_picture(
        prov=ProvenanceItem(
            page_no=2,
            bbox=BoundingBox(l=70, t=190, r=210, b=250, coord_origin=CoordOrigin.TOPLEFT),
            charspan=(0, 0),
        )
    )

    class StubConverter:
        def convert(self, _stream):
            return SimpleNamespace(document=dl_doc)

    parser = PdfParser(converter=StubConverter(), use_docling=True)
    extracted = parser.parse(pdf_path, render_pages=False, deep_extraction=True)

    p1 = extracted.pages[0]
    assert p1.slide_title == "N-gram Overview"
    assert p1.has_equations is True
    assert p1.has_tables is True
    assert len(p1.tables) == 1
    assert "| Bigram | 120 |" in p1.tables[0].markdown_table
    assert len(p1.assets) == 1
    assert p1.assets[0].asset_type == "equation"
    assert p1.assets[0].image_bytes.startswith(b"\x89PNG")

    p2 = extracted.pages[1]
    assert p2.has_visuals is True
    assert len(p2.assets) == 1
    assert p2.assets[0].asset_type == "diagram"


def test_docx_parser_supports_rendered_pdf_and_native_fallback(tmp_path: Path) -> None:
    docx_path = tmp_path / "syllabus.docx"
    word = docx.Document()
    word.add_heading("Course Syllabus", level=1)
    word.add_paragraph("Covers tokenization, HMMs, and transformers.")
    tbl = word.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Week"
    tbl.cell(0, 1).text = "Topic"
    tbl.cell(1, 0).text = "1"
    tbl.cell(1, 1).text = "Tokenization"
    word.save(str(docx_path))

    pdf_path = _make_sample_pdf(tmp_path / "converted.pdf")

    class WorkingRenderer:
        def convert_to_pdf(self, _path: Path) -> bytes:
            return pdf_path.read_bytes()

        def render_pdf_pages(self, pdf_bytes: bytes, **_kw) -> list[bytes]:
            return [b"p1", b"p2"]

    pdf_parser = PdfParser(use_docling=False)
    docx_parser = DocxParser(pdf_parser=pdf_parser, renderer=WorkingRenderer())
    rendered_doc = docx_parser.parse(docx_path, render_pages=True, deep_extraction=True)
    assert rendered_doc.metadata_json["parser"] == "libreoffice+pdf"
    assert len(rendered_doc.pages) == 2

    fast_doc = docx_parser.parse(docx_path, render_pages=True, deep_extraction=False)
    assert fast_doc.metadata_json["parser"] == "python-docx-fallback"

    class FailingRenderer:
        def convert_to_pdf(self, _path: Path) -> bytes:
            raise RenderError("docker not running")

        def render_pdf_pages(self, pdf_bytes: bytes, **_kw) -> list[bytes]:
            return []

    fallback_parser = DocxParser(pdf_parser=pdf_parser, renderer=FailingRenderer())
    fallback_doc = fallback_parser.parse(docx_path, render_pages=True, deep_extraction=True)
    assert fallback_doc.metadata_json["parser"] == "python-docx-fallback"
    assert "docker not running" in str(fallback_doc.metadata_json["render_warning"])
    assert len(fallback_doc.pages) == 1
    assert fallback_doc.pages[0].has_tables is True
    assert "Tokenization" in fallback_doc.pages[0].clean_markdown


class _FakeSession:
    def __init__(self, subject: Subject, unit: CourseUnit | None = None) -> None:
        self.subject = subject
        self.unit = unit
        self.added: list[object] = []
        self.documents: list[Document] = []

    def scalar(self, stmt):
        sql_text = str(stmt)
        if "FROM subjects" in sql_text:
            return self.subject
        if "FROM course_units" in sql_text:
            return self.unit
        if "FROM documents" in sql_text:
            return self.documents[0] if self.documents else None
        return None

    def scalars(self, stmt):
        row = self.scalar(stmt)
        rows = [row] if row is not None else []
        return SimpleNamespace(all=lambda: rows)

    def add(self, obj: object) -> None:
        if getattr(obj, "id", None) is None and hasattr(obj, "id"):
            obj.id = uuid.uuid4()
        self.added.append(obj)
        if isinstance(obj, Document):
            self.documents.append(obj)

    def flush(self) -> None:
        for obj in self.added:
            if getattr(obj, "id", None) is None and hasattr(obj, "id"):
                obj.id = uuid.uuid4()


def test_ingestion_service_persists_pages_chunks_assets_and_deduplicates(tmp_path: Path) -> None:
    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[1])
    s1.shapes.title.text = "Byte Pair Encoding"
    s1.placeholders[1].text_frame.text = "Subword tokenization merges frequent character pairs."
    s1.notes_slide.notes_text_frame.text = "Show BPE merge steps."
    pptx_path = tmp_path / "lec01.pptx"
    prs.save(str(pptx_path))

    storage = LocalFilesystemStorage(tmp_path / "storage")
    subject = Subject(id=uuid.uuid4(), code="CS401", name="NLP", aliases=[], syllabus_json={})
    unit = CourseUnit(id=uuid.uuid4(), subject_id=subject.id, unit_order=1, title="Tokenization")

    class StubRenderer:
        def convert_to_pdf(self, _p: Path) -> bytes:
            return b"%PDF"

        def render_pdf_pages(self, _b: bytes, **_kw) -> list[bytes]:
            return [b"webp-slide-1"]

    pdf_parser = PdfParser(use_docling=False)
    pptx_parser = PptxParser(renderer=StubRenderer())
    docx_parser = DocxParser(pdf_parser=pdf_parser, renderer=StubRenderer())
    service = IngestionService(
        storage=storage,
        pptx_parser=pptx_parser,
        pdf_parser=pdf_parser,
        docx_parser=docx_parser,
    )

    session = _FakeSession(subject=subject, unit=unit)
    res1 = service.ingest_file(session, pptx_path, subject_code="CS401", unit_order=1)

    assert res1.skipped is False
    assert res1.total_pages == 1
    assert res1.total_chunks == 2  # slide text + speaker note
    assert any(isinstance(o, Page) for o in session.added)
    assert sum(isinstance(o, Chunk) for o in session.added) == 2
    assert any(isinstance(o, IngestionJob) and o.status == "completed" for o in session.added)

    # Stored slide image exists on disk
    page_row = next(o for o in session.added if isinstance(o, Page))
    assert page_row.rendered_image_key is not None
    assert storage.read_bytes(page_row.rendered_image_key) == b"webp-slide-1"

    # Re-ingesting identical SHA-256 skips cleanly
    session.documents[0].pages = [page_row]
    page_row.chunks = [o for o in session.added if isinstance(o, Chunk)]
    page_row.tables = [o for o in session.added if isinstance(o, StructuredTable)]
    page_row.visual_assets = [o for o in session.added if isinstance(o, VisualAsset)]

    res2 = service.ingest_file(session, pptx_path, subject_code="CS401", unit_order=1)
    assert res2.skipped is True


def test_pdf_parser_pymupdf_first_gating_and_text_only_mode(tmp_path: Path) -> None:
    pdf_path = tmp_path / "digital.pdf"
    doc = fitz.open()
    p1 = doc.new_page(width=612, height=792)
    p1.insert_text((72, 90), "Lecture 2: N-gram Language Models and Smoothing", fontsize=16)
    p2 = doc.new_page(width=612, height=792)
    p2.insert_text((72, 90), "Perplexity Definition and Cross-Entropy Evaluation", fontsize=16)
    doc.save(str(pdf_path))
    doc.close()
    calls: list[bool] = []

    class TrackingParser(PdfParser):
        def _run_docling(self, pdf_bytes: bytes, source_name: str, *, do_ocr: bool = False):
            calls.append(do_ocr)
            return None

    parser = TrackingParser(use_docling=True)

    # Default (deep_extraction=False, parse_images=True) skips Docling on digital PDF
    fast_doc = parser.parse(pdf_path, render_pages=True, parse_images=True, deep_extraction=False)
    assert calls == []
    assert fast_doc.pages[0].rendered_image_bytes is not None

    # Text-only + deep_extraction=False skips Docling, rendering, and visuals
    text_doc = parser.parse(pdf_path, render_pages=True, parse_images=False, deep_extraction=False)
    assert calls == []
    assert text_doc.pages[0].rendered_image_bytes is None
    assert text_doc.pages[1].has_visuals is False

    # Deep extraction on digital PDF runs Docling with do_ocr=False
    parser.parse(pdf_path, render_pages=False, parse_images=True, deep_extraction=True)
    assert calls == [False]

    # Scanned-like PDF triggers do_ocr=True when parse_images=True
    scanned_path = tmp_path / "scanned.pdf"
    sdoc = fitz.open()
    spage = sdoc.new_page(width=400, height=400)
    shape = spage.new_shape()
    shape.draw_rect(fitz.Rect(20, 20, 200, 200))
    shape.finish(color=(0, 0, 0))
    shape.commit()
    sdoc.save(str(scanned_path))
    sdoc.close()

    calls.clear()
    parser.parse(scanned_path, render_pages=False, parse_images=True, deep_extraction=False)
    assert calls == [True]
