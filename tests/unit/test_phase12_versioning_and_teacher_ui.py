"""Unit tests for document versioning, rollback, curriculum edit/delete, and teacher UI."""

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import fitz
from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer
from acadmess.auth.passwords import hash_password
from acadmess.config import Settings
from acadmess.db.models import (
    CourseUnit,
    Document,
    IngestionJob,
    Page,
    SemesterCourse,
    Subject,
    User,
)
from acadmess.ingestion.docx_parser import DocxParser
from acadmess.ingestion.pdf_parser import PdfParser
from acadmess.ingestion.pipeline import IngestionService
from acadmess.ingestion.pptx_parser import PptxParser
from acadmess.providers.rerankers import NoOpRerankerProvider
from acadmess.retrieval.search import RetrievalService
from acadmess.storage.local import LocalFilesystemStorage


def _pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=400, height=300)
    page.insert_text((40, 60), text, fontsize=14)
    data = doc.tobytes()
    doc.close()
    return data


def _build_teacher_env(tmp_path: Path):
    storage = LocalFilesystemStorage(tmp_path / "storage")
    admin_id = uuid.uuid4()
    subj_id = uuid.uuid4()
    admin_user = User(
        id=admin_id,
        email="admin@uni.edu",
        password_hash=hash_password("adminpass123"),
        full_name="Prof Admin",
        role="admin",
        university="UniA",
        is_active=True,
    )
    subj = Subject(
        id=subj_id,
        university="UniA",
        code="NLP101",
        name="Natural Language Processing",
        aliases=[],
        syllabus_json={},
    )
    state: dict[str, list] = {
        "users": [admin_user],
        "subjects": [subj],
        "units": [],
        "offerings": [],
        "docs": [],
        "pages": [],
        "jobs": [],
    }

    class _FakeScalars:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

    class _FakeSess:
        def scalar(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            if "FROM users" in sql:
                for val in params.values():
                    for u in state["users"]:
                        if u.id == val or u.email == val:
                            return u
                return None
            if "FROM subjects" in sql:
                for s in state["subjects"]:
                    if any(v in {s.id, s.code, s.university} for v in params.values()):
                        if "subjects.code" in sql:
                            if s.code in params.values():
                                return s
                        else:
                            return s
                return None
            if "FROM course_units" in sql:
                return None
            if "FROM semester_courses" in sql:
                for o in state["offerings"]:
                    if o.id in params.values():
                        return o
                return None
            if "FROM documents" in sql:
                for val in params.values():
                    for d in state["docs"]:
                        if d.id == val or d.file_sha256 == val:
                            return d
                return None
            return None

        def scalars(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            if "FROM subjects" in sql:
                return _FakeScalars(list(state["subjects"]))
            if "FROM course_units" in sql:
                return _FakeScalars(list(state["units"]))
            if "FROM semester_courses" in sql:
                return _FakeScalars(list(state["offerings"]))
            if "FROM documents" in sql:
                if "WHERE documents.previous_version_id" in sql:
                    pid = next(iter(params.values()), None)
                    return _FakeScalars([d for d in state["docs"] if d.previous_version_id == pid])
                if "WHERE documents.version_group_id" in sql:
                    gid = next(iter(params.values()), None)
                    rows = [d for d in state["docs"] if d.version_group_id == gid]
                    rows.sort(key=lambda d: d.version_number, reverse=True)
                    return _FakeScalars(rows)
                return _FakeScalars(
                    sorted(state["docs"], key=lambda d: d.version_number, reverse=True)
                )
            return _FakeScalars([])

        def execute(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            if sql.startswith("UPDATE documents"):
                if "is_published" in params:
                    gid = params.get("version_group_id_1")
                    exclude_id = params.get("id_1")
                    new_pub = params.get("is_published")
                    for d in state["docs"]:
                        if d.version_group_id == gid and d.id != exclude_id:
                            d.is_published = new_pub
                if "previous_version_id" in params:
                    target_prev = params.get("previous_version_id_1")
                    new_prev = params.get("previous_version_id")
                    for d in state["docs"]:
                        if d.previous_version_id == target_prev:
                            d.previous_version_id = new_prev
            return None

        def add(self, obj):
            if getattr(obj, "id", None) is None and hasattr(obj, "id"):
                obj.id = uuid.uuid4()
            if isinstance(obj, SemesterCourse):
                obj.subject = subj
                state["offerings"].append(obj)
            elif isinstance(obj, CourseUnit):
                state["units"].append(obj)
            elif isinstance(obj, Document):
                obj.subject = subj
                obj.unit = None
                obj.pages = []
                obj.created_at = datetime.now(UTC)
                state["docs"].append(obj)
            elif isinstance(obj, Page):
                obj.tables = []
                obj.visual_assets = []
                obj.chunks = []
                parent = next((d for d in state["docs"] if d.id == obj.document_id), None)
                if parent is not None:
                    parent.pages.append(obj)
                state["pages"].append(obj)
            elif isinstance(obj, IngestionJob):
                state["jobs"].append(obj)

        def delete(self, obj):
            if obj in state["offerings"]:
                state["offerings"].remove(obj)
            if obj in state["docs"]:
                state["docs"].remove(obj)

        def flush(self):
            pass

    @contextmanager
    def _session_provider():
        yield _FakeSess()

    class _StubEmbedder:
        model_name = "BAAI/bge-base-en-v1.5"
        dimension = 768

        def embed_documents(self, texts):
            return [[0.1] * 768 for _ in texts]

        def embed_query(self, _q):
            return [0.1] * 768

    pdf_parser = PdfParser(use_docling=False)
    ingestion_svc = IngestionService(
        storage=storage,
        pptx_parser=PptxParser(),
        pdf_parser=pdf_parser,
        docx_parser=DocxParser(pdf_parser=pdf_parser),
    )
    cfg = Settings(
        storage_root=tmp_path / "storage",
        org_mode=True,
        session_secret="test-secret-0123456789abcdef0123",
    )
    container = ApiContainer(
        settings=cfg,
        session_provider=_session_provider,
        storage=storage,
        ingestion_service=ingestion_svc,
        embedding_provider=_StubEmbedder(),
        retrieval_service=RetrievalService(
            embedding_provider=_StubEmbedder(),
            reranker_provider=NoOpRerankerProvider(),
        ),
    )
    return TestClient(create_app(container=container, mount_mcp=False)), state


def test_document_versioning_staging_publish_and_rollback(tmp_path: Path) -> None:
    client, state = _build_teacher_env(tmp_path)

    with client:
        # Admin login supports ?next= redirect (and ignores external // redirects)
        redir_resp = client.get("/ui/documents/" + str(uuid.uuid4()), follow_redirects=False)
        assert redir_resp.status_code == 303
        assert redir_resp.headers["location"].startswith("/login?next=%2Fui%2Fdocuments%2F")

        login = client.post(
            "/admin/login",
            data={"email": "admin@uni.edu", "password": "adminpass123", "next": "//evil.example"},
            follow_redirects=False,
        )
        assert login.status_code == 303
        assert login.headers["location"] == "/app"

        # 1. Upload v1 as published
        up1 = client.post(
            "/api/documents/upload",
            data={"subject_code": "NLP101", "university": "UniA", "is_published": "true"},
            files={"file": ("NLP_Lecture_01.pdf", _pdf_bytes("Lecture 1 v1"), "application/pdf")},
        )
        assert up1.status_code == 201
        v1_id = uuid.UUID(up1.json()["document_id"])
        assert up1.json()["version_number"] == 1
        assert up1.json()["is_published"] is True

        # 2. Upload v2 via /versions -> MUST stay Draft while v1 remains live!
        up2 = client.post(
            f"/api/documents/{v1_id}/versions",
            files={
                "file": (
                    "NLP_Lecture_01_fixed.pdf",
                    _pdf_bytes("Lecture 1 v2"),
                    "application/pdf",
                )
            },
        )
        assert up2.status_code == 201
        v2_id = uuid.UUID(up2.json()["document_id"])
        assert up2.json()["version_number"] == 2
        assert up2.json()["is_published"] is False
        v1_doc = next(d for d in state["docs"] if d.id == v1_id)
        v2_doc = next(d for d in state["docs"] if d.id == v2_id)
        assert v1_doc.is_published is True
        assert v2_doc.is_published is False

        # 3. Teacher can inspect Draft v2 slides & version history in UI
        insp = client.get(f"/ui/documents/{v2_id}")
        assert insp.status_code == 200
        assert "Version History" in insp.text
        assert "v2" in insp.text and "v1" in insp.text
        assert "Upload Draft Version" in insp.text

        # 4. Teacher publishes v2 -> v1 automatically becomes archived (Draft/unpublished)
        pub2 = client.patch(f"/api/documents/{v2_id}", json={"is_published": True})
        assert pub2.status_code == 200
        assert v2_doc.is_published is True
        assert v1_doc.is_published is False

        versions_resp = client.get(f"/api/documents/{v2_id}/versions")
        assert versions_resp.status_code == 200
        versions_data = versions_resp.json()
        assert [v["version_number"] for v in versions_data] == [2, 1]
        assert [v["is_published"] for v in versions_data] == [True, False]

        # 5. Teacher rolls back to v1 -> v1 becomes live and v2 becomes unpublished
        rb1 = client.patch(f"/api/documents/{v1_id}", json={"is_published": True})
        assert rb1.status_code == 200
        assert v1_doc.is_published is True
        assert v2_doc.is_published is False


def test_curriculum_toggle_delete_and_scalable_teacher_dashboard(tmp_path: Path) -> None:
    client, state = _build_teacher_env(tmp_path)

    with client:
        client.post(
            "/admin/login",
            data={"email": "admin@uni.edu", "password": "adminpass123"},
            follow_redirects=False,
        )

        # Assign curriculum offering, toggle elective, then remove offering
        assign = client.post(
            "/api/curriculum",
            json={
                "university": "UniA",
                "program": "BTech CSE",
                "semester": 5,
                "subject_code": "NLP101",
                "is_elective": False,
            },
        )
        assert assign.status_code == 201
        offering_id = assign.json()["id"]

        patched = client.patch(
            f"/api/curriculum/{offering_id}",
            json={"is_elective": True, "elective_group": "AI Track"},
        )
        assert patched.status_code == 200
        assert patched.json()["is_elective"] is True
        assert patched.json()["elective_group"] == "AI Track"

        dash = client.get("/app")
        assert dash.status_code == 200
        assert "Your Subjects" in dash.text
        assert "Recent Materials" in dash.text
        assert "global-search-input" in dash.text
        assert "Semester Curriculum" in dash.text

        curr_page = client.get("/ui/curriculum")
        assert curr_page.status_code == 200
        assert "Semester Curriculum &amp; Electives" in curr_page.text

        mats_page = client.get("/ui/materials")
        assert mats_page.status_code == 200
        assert "Materials &amp; Versions" in mats_page.text

        removed = client.delete(f"/api/curriculum/{offering_id}")
        assert removed.status_code == 204
        assert state["offerings"] == []
        # Underlying subject stays intact
        assert len(state["subjects"]) == 1
