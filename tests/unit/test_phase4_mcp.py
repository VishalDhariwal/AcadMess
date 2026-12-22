"""Unit tests for Phase 4 MCP server, tools, resources, and image delivery."""

import base64
import io
import json
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
from mcp.types import ImageContent, TextContent
from PIL import Image as PILImage

from acadmess.db.models import CourseUnit, Document, Page, StructuredTable, Subject, VisualAsset
from acadmess.mcp.handlers import AcademicToolHandler
from acadmess.mcp.server import TUTOR_INSTRUCTIONS, create_mcp_server
from acadmess.providers.rerankers import NoOpRerankerProvider
from acadmess.retrieval.models import Citation, SearchCandidate
from acadmess.retrieval.search import RetrievalService
from acadmess.storage.local import LocalFilesystemStorage


def _webp_bytes() -> bytes:
    buf = io.BytesIO()
    PILImage.new("RGB", (40, 30), color=(20, 90, 180)).save(buf, format="WEBP")
    return buf.getvalue()


def _make_fixtures(tmp_path: Path):
    storage = LocalFilesystemStorage(tmp_path / "storage")
    subj_id = uuid.uuid4()
    unit_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    page1_id = uuid.uuid4()
    page2_id = uuid.uuid4()
    asset_id = uuid.uuid4()

    slide_key = f"subjects/{subj_id}/docs/{doc_id}/pages/page_0001.webp"
    crop_key = f"subjects/{subj_id}/docs/{doc_id}/assets/page_0001_asset_000.png"
    storage.save_bytes(slide_key, _webp_bytes())
    png_buf = io.BytesIO()
    PILImage.new("RGB", (20, 20), color=(200, 40, 40)).save(png_buf, format="PNG")
    storage.save_bytes(crop_key, png_buf.getvalue())

    subject = Subject(
        id=subj_id,
        code="CS401",
        name="Natural Language Processing",
        term="Fall 2026",
        aliases=["NLP"],
        syllabus_json={},
    )
    unit = CourseUnit(id=unit_id, subject_id=subj_id, unit_order=1, title="Sequence Models")
    asset = VisualAsset(
        id=asset_id,
        page_id=page1_id,
        document_id=doc_id,
        subject_id=subj_id,
        asset_index=0,
        asset_type="diagram",
        title="LSTM Cell",
        description="Cell state with forget gate",
        image_storage_key=crop_key,
        confidence="high",
    )
    table = StructuredTable(
        id=uuid.uuid4(),
        page_id=page1_id,
        document_id=doc_id,
        subject_id=subj_id,
        table_index=0,
        caption="Gates",
        headers_json=["Gate", "Activation"],
        rows_json=[["Forget", "Sigmoid"]],
        markdown_table="| Gate | Activation |\n| --- | --- |\n| Forget | Sigmoid |",
        summary_text="Gates summary",
    )
    page1 = Page(
        id=page1_id,
        document_id=doc_id,
        page_number=1,
        slide_title="LSTM Gates",
        raw_text="Forget gate controls memory retention.",
        clean_markdown="# LSTM Gates\n\nForget gate controls memory retention.",
        speaker_notes="Stress sigmoid range [0,1].",
        rendered_image_key=slide_key,
        has_visuals=True,
        has_tables=True,
        has_equations=False,
        tables=[table],
        visual_assets=[asset],
    )
    page2 = Page(
        id=page2_id,
        document_id=doc_id,
        page_number=2,
        slide_title="GRU Simplification",
        raw_text="GRU merges cell and hidden state.",
        clean_markdown="# GRU Simplification\n\nGRU merges cell and hidden state.",
        has_visuals=False,
        has_tables=False,
        has_equations=False,
        tables=[],
        visual_assets=[],
    )
    doc = Document(
        id=doc_id,
        subject_id=subj_id,
        unit_id=unit_id,
        doc_order=1,
        title="Lecture 3 - LSTMs",
        doc_type="slides",
        source_filename="lec03.pptx",
        source_mime_type="application/pptx",
        file_sha256="deadbeef",
        source_storage_key="src",
        total_pages=2,
        ingestion_status="ready",
        subject=subject,
        unit=unit,
        pages=[page1, page2],
    )
    subject.units = [unit]
    subject.documents = [doc]
    page1.document = doc
    asset.page = page1

    class _FakeExecResult:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

    class _FakeSession:
        def scalar(self, stmt):
            sql = str(stmt)
            if "FROM visual_assets" in sql:
                return asset
            if "FROM pages" in sql:
                return page1
            if "FROM documents" in sql:
                return doc
            if "FROM subjects" in sql:
                return subject
            return None

        def scalars(self, stmt):
            sql = str(stmt)
            if "FROM subjects" in sql:
                return _FakeExecResult([subject])
            if "FROM pages" in sql:
                return _FakeExecResult([page1, page2])
            return _FakeExecResult([])

        def execute(self, stmt):
            sql = str(stmt)
            if "FROM documents" in sql:
                return _FakeExecResult([(subj_id, 1)])
            if "FROM course_units" in sql:
                return _FakeExecResult([(subj_id, 1)])
            return _FakeExecResult([])

    @contextmanager
    def _session_provider():
        yield _FakeSession()

    class _StubEmbedder:
        model_name = "BAAI/bge-base-en-v1.5"
        dimension = 768

        def embed_documents(self, texts):
            return [[0.1] * 768 for _ in texts]

        def embed_query(self, _q):
            return [0.1] * 768

    citation = Citation(
        subject_id=subj_id,
        subject_code="CS401",
        subject_name="Natural Language Processing",
        unit_order=1,
        unit_title="Sequence Models",
        document_id=doc_id,
        document_title="Lecture 3 - LSTMs",
        doc_type="slides",
        doc_order=1,
        page_id=page1_id,
        page_number=1,
        slide_title="LSTM Gates",
    )
    cand = SearchCandidate(
        candidate_key=f"chunk:{page1_id}",
        source_kind="chunk",
        item_id=uuid.uuid4(),
        citation=citation,
        snippet="Forget gate controls memory retention.",
        scoring_text="Forget gate controls memory retention.",
        dense_score=0.86,
        has_visuals=True,
        has_tables=True,
        rendered_image_key=slide_key,
        asset_ids=[asset_id],
    )

    class _StubStore:
        def fetch_material_candidates(self, *_a, **_kw):
            return [cand], [cand]

        def fetch_visual_candidates(self, *_a, **_kw):
            v_cand = cand.model_copy(
                update={
                    "candidate_key": f"asset:{asset_id}",
                    "source_kind": "visual_asset",
                    "item_id": asset_id,
                    "snippet": "Cell state with forget gate",
                }
            )
            return [v_cand], [v_cand]

    retrieval = RetrievalService(
        embedding_provider=_StubEmbedder(),
        reranker_provider=NoOpRerankerProvider(),
        candidate_store=_StubStore(),
    )
    handler = AcademicToolHandler(
        session_provider=_session_provider,
        storage=storage,
        retrieval_service=retrieval,
    )
    return handler, subj_id, doc_id, page1_id, asset_id


@pytest.mark.asyncio
async def test_mcp_server_lists_all_read_only_tools_and_resources(tmp_path: Path) -> None:
    handler, *_ = _make_fixtures(tmp_path)
    mcp = create_mcp_server(handler)

    assert "Acadmess" in (mcp.instructions or "")
    assert TUTOR_INSTRUCTIONS == mcp.instructions

    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == {
        "list_subjects",
        "get_course_outline",
        "search_course_materials",
        "search_visual_assets",
        "get_slide_content",
        "get_slide_image",
        "get_related_slides",
        "list_quick_documents",
        "read_quick_document",
        "get_quick_document_image",
    }

    resources = await mcp.list_resources()
    assert any(str(r.uri) == "acadmess://subjects" for r in resources)

    # Streamable HTTP ASGI app mounts cleanly for remote/ChatGPT clients
    http_app = mcp.streamable_http_app()
    assert http_app is not None


def _extract_json(res):
    if isinstance(res, tuple):
        return res[1]
    return json.loads(res[0].text)


@pytest.mark.asyncio
async def test_mcp_tools_execute_end_to_end_and_return_images(tmp_path: Path) -> None:
    handler, _subj_id, doc_id, page1_id, asset_id = _make_fixtures(tmp_path)
    mcp = create_mcp_server(handler)

    subj_payload = _extract_json(await mcp.call_tool("list_subjects", {}))
    assert subj_payload["subjects"][0]["code"] == "CS401"
    assert subj_payload["subjects"][0]["document_count"] == 1

    outline_payload = _extract_json(
        await mcp.call_tool("get_course_outline", {"subject": "CS401"})
    )
    assert outline_payload["units"][0]["documents"][0]["total_pages"] == 2

    search_payload = _extract_json(
        await mcp.call_tool(
            "search_course_materials", {"query": "forget gate", "subject": "CS401"}
        )
    )
    assert search_payload["status"] == "ok"
    assert search_payload["evidence_strength"] == "high"
    assert search_payload["hits"][0]["has_visuals"] is True

    visual_payload = _extract_json(
        await mcp.call_tool(
            "search_visual_assets", {"query": "LSTM cell", "subject": "CS401"}
        )
    )
    assert visual_payload["hits"][0]["source_kind"] == "visual_asset"

    content_payload = _extract_json(
        await mcp.call_tool(
            "get_slide_content",
            {"document_id": str(doc_id), "page_number": 1, "end_page": 2},
        )
    )
    assert len(content_payload["pages"]) == 2
    assert content_payload["pages"][0]["speaker_notes"] == "Stress sigmoid range [0,1]."

    related_payload = _extract_json(
        await mcp.call_tool(
            "get_related_slides", {"page_id": str(page1_id), "window": 1}
        )
    )
    assert len(related_payload["pages"]) == 2

    # Full rendered slide (defaults to stored WebP to avoid CPU re-encoding)
    img_res = await mcp.call_tool("get_slide_image", {"page_id": str(page1_id)})
    img_blocks = img_res[0] if isinstance(img_res, tuple) else img_res
    assert isinstance(img_blocks[0], TextContent)
    assert isinstance(img_blocks[1], ImageContent)
    assert img_blocks[1].mimeType == "image/webp"
    assert base64.b64decode(img_blocks[1].data).startswith(b"RIFF")

    # Cropped asset image
    crop_res = await mcp.call_tool(
        "get_slide_image", {"asset_id": str(asset_id), "output_format": "png"}
    )
    crop_blocks = crop_res[0] if isinstance(crop_res, tuple) else crop_res
    assert isinstance(crop_blocks[1], ImageContent)
    assert base64.b64decode(crop_blocks[1].data).startswith(b"\x89PNG")
