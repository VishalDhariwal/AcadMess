"""Unit tests for Phase 9 admin authentication, curriculum API, and publish toggle."""

import uuid
from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer
from acadmess.auth import (
    ADMIN_COOKIE_NAME,
    create_admin_session_token,
    hash_password,
    verify_admin_session_token,
)
from acadmess.config import Settings
from acadmess.db.models import Document, Page, SemesterCourse, Subject, User
from acadmess.providers.rerankers import NoOpRerankerProvider
from acadmess.retrieval.search import RetrievalService
from acadmess.storage.local import LocalFilesystemStorage


def test_admin_session_token_roundtrip_and_expiry() -> None:
    uid = uuid.uuid4()
    secret = "test-session-secret-0123456789abcdef"
    tok = create_admin_session_token(user_id=uid, role="admin", secret=secret, ttl_seconds=60)
    claims = verify_admin_session_token(tok, secret)
    assert claims is not None
    assert claims.user_id == uid
    assert claims.role == "admin"

    assert verify_admin_session_token(tok + "tamper", secret) is None
    assert verify_admin_session_token(tok, "wrong-secret") is None

    expired = create_admin_session_token(
        user_id=uid, role="admin", secret=secret, ttl_seconds=-10
    )
    assert verify_admin_session_token(expired, secret) is None


def _build_org_admin_client(tmp_path: Path):
    storage = LocalFilesystemStorage(tmp_path / "storage")
    admin_id = uuid.uuid4()
    student_id = uuid.uuid4()
    subj_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    page_id = uuid.uuid4()

    admin_user = User(
        id=admin_id,
        email="admin@uni.edu",
        password_hash=hash_password("adminpass123"),
        full_name="Uni Admin",
        role="admin",
        is_active=True,
    )
    student_user = User(
        id=student_id,
        email="student@uni.edu",
        password_hash=hash_password("studentpass123"),
        full_name="Sem 5 Student",
        role="student",
        university="UniA",
        program="CSE",
        current_semester=5,
        is_active=True,
    )
    subject = Subject(
        id=subj_id,
        university="UniA",
        code="CSET245",
        name="Segmentation",
        aliases=[],
        syllabus_json={},
    )
    page = Page(
        id=page_id,
        document_id=doc_id,
        page_number=1,
        slide_title="U-Net",
        raw_text="U-Net",
        clean_markdown="# U-Net",
        has_visuals=False,
        has_tables=False,
        has_equations=False,
        tables=[],
        visual_assets=[],
    )
    doc = Document(
        id=doc_id,
        subject_id=subj_id,
        doc_order=1,
        title="Lecture 1",
        doc_type="slides",
        source_filename="lec1.pptx",
        source_mime_type="application/pptx",
        file_sha256="abc",
        source_storage_key="src",
        total_pages=1,
        ingestion_status="ready",
        is_published=True,
        metadata_json={},
        subject=subject,
        unit=None,
        pages=[page],
    )
    subject.units = []
    subject.documents = [doc]
    offerings: list[SemesterCourse] = []

    users_by_email = {"admin@uni.edu": admin_user, "student@uni.edu": student_user}
    users_by_id = {admin_id: admin_user, student_id: student_user}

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
                for v in params.values():
                    if isinstance(v, uuid.UUID) and v in users_by_id:
                        return users_by_id[v]
                    if isinstance(v, str) and v in users_by_email:
                        return users_by_email[v]
                return None
            if "FROM subjects" in sql:
                return subject
            if "FROM semester_courses" in sql:
                return None
            if "FROM documents" in sql:
                return doc
            return None

        def scalars(self, stmt):
            sql = str(stmt)
            if "FROM subjects" in sql:
                return _FakeScalars([subject])
            if "FROM semester_courses" in sql:
                return _FakeScalars(offerings)
            if "FROM documents" in sql:
                return _FakeScalars([doc])
            return _FakeScalars([])

        def add(self, obj):
            if getattr(obj, "id", None) is None and hasattr(obj, "id"):
                obj.id = uuid.uuid4()
            if isinstance(obj, SemesterCourse):
                obj.subject = subject
                offerings.append(obj)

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

    cfg = Settings(
        storage_root=tmp_path / "storage",
        org_mode=True,
        session_secret="test-org-secret-0123456789abcdef",
    )
    container = ApiContainer(
        settings=cfg,
        session_provider=_session_provider,
        storage=storage,
        retrieval_service=RetrievalService(
            embedding_provider=_StubEmbedder(),
            reranker_provider=NoOpRerankerProvider(),
        ),
    )
    app = create_app(container=container, mount_mcp=False)
    return TestClient(app), cfg, student_id, doc_id, offerings, doc


def test_org_mode_blocks_unauthenticated_and_non_admin_users(tmp_path: Path) -> None:
    client, cfg, student_id, doc_id, _offerings, _doc = _build_org_admin_client(tmp_path)

    # org_mode is not an authentication bypass switch, even in development.
    cfg.org_mode = False
    cfg.env_mode = "production"
    assert client.get("/api/curriculum").status_code == 401
    no_admin_ui = client.get("/ui/curriculum", follow_redirects=False)
    assert no_admin_ui.status_code == 303
    assert no_admin_ui.headers["location"].startswith("/login?next=")
    cfg.env_mode = "dev"
    cfg.org_mode = True

    # Unauthenticated UI redirects to /login; REST API returns 401
    assert client.get("/").status_code == 200
    ui_resp = client.get("/app", follow_redirects=False)
    assert ui_resp.status_code == 303
    assert ui_resp.headers["location"] == "/login?next=%2Fapp"

    assert client.get("/api/subjects").status_code == 401
    assert client.post("/api/curriculum", json={}).status_code == 401
    assert client.get(f"/ui/documents/{doc_id}", follow_redirects=False).status_code == 303

    # Student login on /admin/login fails with 403
    stu_login = client.post(
        "/admin/login",
        data={"email": "student@uni.edu", "password": "studentpass123"},
    )
    assert stu_login.status_code == 403
    assert ADMIN_COOKIE_NAME not in stu_login.cookies

    # Even a valid signed token for a student role gets 403 on admin API/UI
    stu_tok = create_admin_session_token(
        user_id=student_id, role="student", secret=cfg.session_secret
    )
    client.cookies.set(ADMIN_COOKIE_NAME, stu_tok)
    assert client.get("/api/subjects").status_code == 403
    assert client.get("/api/curriculum").status_code == 403
    assert client.get("/app").status_code == 403


def test_admin_login_curriculum_and_publish_toggle_flow(tmp_path: Path) -> None:
    client, _cfg, _student_id, doc_id, offerings, doc = _build_org_admin_client(tmp_path)

    login_page = client.get("/admin/login")
    assert login_page.status_code == 200
    assert "Faculty and admin sign in" in login_page.text
    assert "Faculty / Admin Email" not in login_page.text

    bad = client.post(
        "/admin/login",
        data={"email": "admin@uni.edu", "password": "wrong-password"},
    )
    assert bad.status_code == 401

    ok = client.post(
        "/admin/login",
        data={"email": "admin@uni.edu", "password": "adminpass123"},
        follow_redirects=False,
    )
    assert ok.status_code == 303
    assert ok.headers["location"] == "/app"
    assert ADMIN_COOKIE_NAME in ok.cookies

    # Admin can now view dashboard, assign semester curriculum, and toggle publish state
    dash = client.get("/app")
    assert dash.status_code == 200
    assert "Semester Curriculum" in dash.text

    curr = client.post(
        "/api/curriculum",
        json={
            "university": "UniA",
            "program": "CSE",
            "semester": 5,
            "subject_code": "CSET245",
            "is_elective": True,
            "elective_group": "AI Track",
        },
    )
    assert curr.status_code == 201
    assert curr.json()["is_elective"] is True
    assert len(offerings) == 1

    unpub = client.patch(f"/api/documents/{doc_id}", json={"is_published": False})
    assert unpub.status_code == 200
    assert unpub.json()["is_published"] is False
    assert doc.is_published is False

    inspector = client.get(f"/ui/documents/{doc_id}")
    assert inspector.status_code == 200
    assert "Draft" in inspector.text

    # Logout invalidates session
    out = client.get("/admin/logout", follow_redirects=False)
    assert out.status_code == 303
    assert client.get("/api/subjects").status_code == 401
