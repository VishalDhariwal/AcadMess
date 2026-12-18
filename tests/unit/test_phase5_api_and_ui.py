"""Unit tests for Phase 5 FastAPI management API and Slide Inspector UI."""

import io
import uuid
from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image as PILImage
from pptx import Presentation

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer
from acadmess.config import Settings
from acadmess.db.models import CourseUnit, Document, Page, StructuredTable, Subject, VisualAsset
from acadmess.ingestion.docx_parser import DocxParser
from acadmess.ingestion.pdf_parser import PdfParser
from acadmess.ingestion.pipeline import IngestionService
from acadmess.ingestion.pptx_parser import PptxParser
from acadmess.providers.rerankers import NoOpRerankerProvider
from acadmess.retrieval.search import RetrievalService
from acadmess.storage.local import LocalFilesystemStorage


def _webp_bytes() -> bytes:
    buf = io.BytesIO()
    PILImage.new("RGB", (40, 30), color=(30, 120, 210)).save(buf, format="WEBP")
    return buf.getvalue()


def _build_test_client(tmp_path: Path):
    storage = LocalFilesystemStorage(tmp_path / "storage")
    subj_id = uuid.uuid4()
    unit_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    page_id = uuid.uuid4()
    asset_id = uuid.uuid4()

    slide_key = f"subjects/{subj_id}/docs/{doc_id}/pages/page_0001.webp"
    crop_key = f"subjects/{subj_id}/docs/{doc_id}/assets/page_0001_asset_000.png"
    storage.save_bytes(slide_key, _webp_bytes())
    png_buf = io.BytesIO()
    PILImage.new("RGB", (20, 20), color=(180, 40, 40)).save(png_buf, format="PNG")
    storage.save_bytes(crop_key, png_buf.getvalue())

    subject = Subject(
        id=subj_id,
        code="CS401",
        name="Natural Language Processing",
        term="Fall 2026",
        aliases=[],
        syllabus_json={},
    )
    unit = CourseUnit(id=unit_id, subject_id=subj_id, unit_order=1, title="Tokenization")
    asset = VisualAsset(
        id=asset_id,
        page_id=page_id,
        document_id=doc_id,
        subject_id=subj_id,
        asset_index=0,
        asset_type="diagram",
        title="BPE Diagram",
        description="Initial caption",
        image_storage_key=crop_key,
        confidence="unverified",
    )
    table = StructuredTable(
        id=uuid.uuid4(),
        page_id=page_id,
        document_id=doc_id,
        subject_id=subj_id,
        table_index=0,
        caption="Vocab Sizes",
        headers_json=["Tokenizer", "Size"],
        rows_json=[["BPE", "32k"]],
        markdown_table="| Tokenizer | Size |\n| --- | --- |\n| BPE | 32k |",
        summary_text="Tokenizer sizes",
    )
    page = Page(
        id=page_id,
        document_id=doc_id,
        page_number=1,
        slide_title="Byte Pair Encoding",
        raw_text="Iterative symbol merging",
        clean_markdown="# Byte Pair Encoding\n\nIterative symbol merging",
        speaker_notes="Walk through merge example.",
        rendered_image_key=slide_key,
        has_visuals=True,
        has_tables=True,
        has_equations=False,
        tables=[table],
        visual_assets=[asset],
    )
    doc = Document(
        id=doc_id,
        subject_id=subj_id,
        unit_id=unit_id,
        doc_order=1,
        title="Lecture 1 - Tokenization",
        doc_type="slides",
        source_filename="lec01.pptx",
        source_mime_type="application/pptx",
        file_sha256="abc123",
        source_storage_key=f"subjects/{subj_id}/docs/{doc_id}/source/lec01.pptx",
        total_pages=1,
        ingestion_status="ready",
        metadata_json={},
        subject=subject,
        unit=unit,
        pages=[page],
    )
    storage.save_bytes(doc.source_storage_key, b"fake-pptx")
    subject.units = [unit]
    subject.documents = [doc]

    state = {
        "subjects": [subject],
        "units": [unit],
        "docs": [doc],
        "pages": [page],
        "assets": [asset],
    }

    class _FakeScalars:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

    class _FakeSession:
        def scalar(self, stmt):
            sql = str(stmt)
            if "FROM visual_assets" in sql:
                return state["assets"][0] if state["assets"] else None
            if "FROM pages" in sql:
                return state["pages"][0] if state["pages"] else None
            if "FROM documents" in sql:
                if "documents.file_sha256 =" in sql:
                    return None
                return state["docs"][0] if state["docs"] else None
            if "FROM course_units" in sql:
                return None if "unit_order" in sql and "POST" in sql else state["units"][0]
            if "FROM subjects" in sql:
                return None if "CS999" in str(stmt.compile().params) else state["subjects"][0]
            return None

        def scalars(self, stmt):
            sql = str(stmt)
            if "FROM subjects" in sql:
                return _FakeScalars(state["subjects"])
            if "FROM documents" in sql:
                return _FakeScalars(state["docs"])
            return _FakeScalars([])

        def add(self, obj):
            if getattr(obj, "id", None) is None and hasattr(obj, "id"):
                obj.id = uuid.uuid4()
            if isinstance(obj, Subject):
                obj.units = []
                obj.documents = []
                state["subjects"].append(obj)
            elif isinstance(obj, CourseUnit):
                state["units"].append(obj)
            elif isinstance(obj, Document):
                obj.subject = state["subjects"][0]
                obj.unit = state["units"][0]
                obj.pages = []
                state["docs"].append(obj)

        def delete(self, obj):
            if obj in state["docs"]:
                state["docs"].remove(obj)

        def flush(self):
            pass

    @contextmanager
    def _session_provider():
        yield _FakeSession()

    class _StubEmbedder:
        model_name = "BAAI/bge-base-en-v1.5"
        dimension = 768

        def embed_documents(self, texts):
            return [[0.25] * 768 for _ in texts]

        def embed_query(self, _q):
            return [0.25] * 768

    class _StubRenderer:
        def convert_to_pdf(self, _p: Path) -> bytes:
            return b"%PDF"

        def render_pdf_pages(self, _b: bytes, **_kw) -> list[bytes]:
            return [_webp_bytes()]

    pdf_parser = PdfParser(use_docling=False)
    ingestion_svc = IngestionService(
        storage=storage,
        pptx_parser=PptxParser(renderer=_StubRenderer()),
        pdf_parser=pdf_parser,
        docx_parser=DocxParser(pdf_parser=pdf_parser, renderer=_StubRenderer()),
    )
    retrieval_svc = RetrievalService(
        embedding_provider=_StubEmbedder(),
        reranker_provider=NoOpRerankerProvider(),
    )
    container = ApiContainer(
        settings=Settings(
            org_mode=False,
            dev_owner_mode=True,
            public_base_url="http://127.0.0.1:8080",
        ),
        session_provider=_session_provider,
        storage=storage,
        ingestion_service=ingestion_svc,
        embedding_provider=_StubEmbedder(),
        retrieval_service=retrieval_svc,
    )
    app = create_app(container=container, mount_mcp=True)
    return TestClient(app), storage, subj_id, doc_id, page_id, asset_id, state


def test_health_courses_and_inspector_ui(tmp_path: Path) -> None:
    client, _storage, _subj_id, doc_id, page_id, asset_id, _state = _build_test_client(tmp_path)

    with client:
        assert client.get("/healthz").json() == {"status": "ok"}

        subjects = client.get("/api/subjects").json()
        assert len(subjects) == 1
        assert subjects[0]["code"] == "CS401"

        outline = client.get("/api/subjects/CS401/outline").json()
        assert outline["units"][0]["documents"][0]["title"] == "Lecture 1 - Tokenization"

        # Dashboard and Slide Inspector HTML pages render cleanly
        dash_resp = client.get("/app")
        assert dash_resp.status_code == 200
        assert "Lecture 1 - Tokenization" in dash_resp.text

        ui_resp = client.get(f"/ui/documents/{doc_id}")
        assert ui_resp.status_code == 200
        assert f"/api/pages/{page_id}/image" in ui_resp.text
        assert f"/api/assets/{asset_id}/image" in ui_resp.text
        assert "Walk through merge example." in ui_resp.text

        # Image streaming endpoints
        slide_img = client.get(f"/api/pages/{page_id}/image")
        assert slide_img.status_code == 200
        assert slide_img.headers["content-type"] == "image/webp"

        crop_img = client.get(f"/api/assets/{asset_id}/image")
        assert crop_img.status_code == 200
        assert crop_img.headers["content-type"] == "image/png"


def test_upload_rejects_unsupported_type_and_ingests_pptx_and_edits_asset(tmp_path: Path) -> None:
    client, storage, _subj_id, doc_id, _page_id, asset_id, state = _build_test_client(tmp_path)

    with client:
        bad = client.post(
            "/api/documents/upload",
            data={"subject_code": "CS401"},
            files={"file": ("notes.exe", b"bad", "application/octet-stream")},
        )
        assert bad.status_code == 415

        prs = Presentation()
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = "Subwords"
        s.placeholders[1].text_frame.text = "BPE merges frequent pairs."
        buf = io.BytesIO()
        prs.save(buf)

        ok = client.post(
            "/api/documents/upload",
            data={"subject_code": "CS401", "doc_type": "slides", "doc_order": "2"},
            files={
                "file": (
                    "lec02.pptx",
                    buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                )
            },
        )
        assert ok.status_code == 201
        assert ok.json()["total_pages"] == 1

        patched = client.patch(
            f"/api/assets/{asset_id}",
            json={
                "title": "Updated BPE Flow",
                "description": "Shows pair frequency merge loop.",
                "extracted_latex": "f(x) = x",
                "confidence": "high",
                "reembed": True,
            },
        )
        assert patched.status_code == 200
        assert patched.json()["title"] == "Updated BPE Flow"
        assert state["assets"][0].embedding == [0.25] * 768

        # Delete removes doc and stored file
        source_key = state["docs"][0].source_storage_key
        assert storage.exists(source_key)
        deleted = client.delete(f"/api/documents/{doc_id}")
        assert deleted.status_code == 204
        assert not storage.exists(source_key)
