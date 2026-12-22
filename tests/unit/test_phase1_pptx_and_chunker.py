"""Unit tests for Phase 1 chunker, formatting, renderer command building, and PPTX/DOCX."""

import io
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from acadmess.config import Settings
from acadmess.ingestion.chunker import chunk_page
from acadmess.ingestion.formatting import table_to_markdown
from acadmess.ingestion.models import ExtractedPage
from acadmess.ingestion.pptx_parser import PptxParser
from acadmess.ingestion.renderer import LibreOfficeRenderer


class FakeRenderer:
    """Stub renderer returning deterministic fake PDF/image bytes."""

    def convert_to_pdf(self, source_path: Path) -> bytes:
        return b"%PDF-FAKE"

    def render_pdf_pages(
        self,
        pdf_bytes: bytes,
        *,
        dpi: int = 160,
        max_width: int = 1600,
        image_format: str = "webp",
    ) -> list[bytes]:
        return [b"fake-webp-slide-1", b"fake-webp-slide-2"]


def test_table_to_markdown_formats_rows_and_escapes_pipes() -> None:
    md = table_to_markdown(["Model", "Score"], [["BERT", "0.91 | best"], ["LSTM", "0.82"]])
    assert "| Model | Score |" in md
    assert "| BERT | 0.91 \\| best |" in md


def test_libreoffice_renderer_builds_docker_command() -> None:
    cfg = Settings(libreoffice_mode="docker", libreoffice_service="libreoffice")
    renderer = LibreOfficeRenderer(cfg)
    cmd = renderer.build_command("job_123", "lec01.pptx")
    assert cmd[:5] == ["docker", "compose", "exec", "-T", "libreoffice"]
    assert "/work/job_123/lec01.pptx" in cmd


def test_pptx_parser_extracts_title_bullets_table_notes_and_image(tmp_path: Path) -> None:
    prs = Presentation()
    slide1 = prs.slides.add_slide(prs.slide_layouts[1])
    slide1.shapes.title.text = "Self-Attention Mechanism"
    body = slide1.placeholders[1].text_frame
    body.text = "Computes attention weights across tokens"
    p2 = body.add_paragraph()
    p2.text = "Uses Query, Key, and Value matrices"
    p2.level = 1
    slide1.notes_slide.notes_text_frame.text = "Emphasize scaling by sqrt(d_k) for exam."

    slide2 = prs.slides.add_slide(prs.slide_layouts[5])
    slide2.shapes.title.text = "Complexity Comparison"
    table_shape = slide2.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(5), Inches(1.5))
    table = table_shape.table
    table.cell(0, 0).text = "Layer"
    table.cell(0, 1).text = "Complexity"
    table.cell(1, 0).text = "Self-Attention"
    table.cell(1, 1).text = "O(n^2 d)"

    img_buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(10, 120, 200)).save(img_buf, format="PNG")
    img_buf.seek(0)
    slide2.shapes.add_picture(img_buf, Inches(1), Inches(4), width=Inches(1.5))

    pptx_path = tmp_path / "nlp_lec04.pptx"
    prs.save(str(pptx_path))

    parser = PptxParser(renderer=FakeRenderer())
    extracted = parser.parse(pptx_path, render_slides=True)

    assert len(extracted.pages) == 2

    p1 = extracted.pages[0]
    assert p1.slide_title == "Self-Attention Mechanism"
    assert "Query, Key, and Value" in p1.clean_markdown
    assert p1.speaker_notes == "Emphasize scaling by sqrt(d_k) for exam."
    assert p1.rendered_image_bytes == b"fake-webp-slide-1"

    p2_page = extracted.pages[1]
    assert p2_page.has_tables is True
    assert p2_page.has_visuals is True
    assert len(p2_page.tables) == 1
    assert p2_page.tables[0].headers == ["Layer", "Complexity"]
    assert len(p2_page.assets) == 1
    assert p2_page.assets[0].image_bytes.startswith(b"\x89PNG")

    text_only = parser.parse(pptx_path, render_slides=True, parse_images=False)
    assert text_only.pages[0].rendered_image_bytes is None
    assert text_only.pages[1].assets == []
    assert text_only.pages[1].has_tables is True


def test_chunk_page_preserves_page_context_and_speaker_notes() -> None:
    page = ExtractedPage(
        page_number=7,
        slide_title="Forget Gate",
        clean_markdown="# Forget Gate\n\nDefinition: Decides what to discard from cell state.",
        speaker_notes="Draw sigmoid activation on board.",
    )
    chunks = chunk_page(
        page,
        subject_code="CS401",
        subject_name="NLP",
        doc_title="Lecture 3",
        unit_title="RNNs and LSTMs",
    )
    assert len(chunks) == 2
    assert chunks[0].chunk_type == "definition"
    expected_prefix = (
        "Course: CS401 - NLP | Unit: RNNs and LSTMs | "
        "Document: Lecture 3 | Page 7: Forget Gate"
    )
    assert expected_prefix in chunks[0].contextual_text
    assert chunks[1].chunk_type == "speaker_note"
    assert "Draw sigmoid activation" in chunks[1].content
