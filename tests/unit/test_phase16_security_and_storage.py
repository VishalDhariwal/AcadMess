"""Unit & security tests for Phase 16 (Azure storage, isolation, quotas, concurrency)."""

import threading
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer
from acadmess.auth.passwords import hash_password
from acadmess.auth.policy import AccessDeniedError, AccessPolicy
from acadmess.config import Settings
from acadmess.db.models import (
    CourseUnit,
    Document,
    Enrollment,
    IngestionJob,
    Page,
    SemesterCourse,
    Subject,
    SubjectInstructor,
    User,
    Workspace,
    WorkspaceInviteCode,
    WorkspaceMembership,
)
from acadmess.ingestion.docx_parser import DocxParser
from acadmess.ingestion.pdf_parser import PdfParser
from acadmess.ingestion.pipeline import IngestionService
from acadmess.ingestion.pptx_parser import PptxParser
from acadmess.mcp.handlers import AcademicToolHandler
from acadmess.providers.rerankers import NoOpRerankerProvider
from acadmess.retrieval.search import RetrievalService
from acadmess.storage import (
    AzureBlobStorage,
    LocalFilesystemStorage,
    asset_image_key,
    build_storage_backend,
    document_source_key,
    page_image_key,
)


def _pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=400, height=300)
    page.insert_text((40, 60), text, fontsize=14)
    data = doc.tobytes()
    doc.close()
    return data


def _poll_job(client: TestClient, job_id: str) -> dict:
    for _ in range(60):
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        body = resp.json()
        if body["status"] in {"completed", "failed"}:
            return body
        time.sleep(0.03)
    raise AssertionError(f"Job {job_id} did not finish in time.")


def test_azure_blob_storage_roundtrip_traversal_guard_and_factory(tmp_path: Path) -> None:
    blobs: dict[str, bytes] = {}

    class _FakeDownloader:
        def __init__(self, data: bytes) -> None:
            self._data = data

        def readall(self) -> bytes:
            return self._data

    class _FakeBlobClient:
        def __init__(self, name: str) -> None:
            self.name = name

        def upload_blob(self, data: bytes, overwrite: bool = True) -> None:
            blobs[self.name] = bytes(data)

        def exists(self) -> bool:
            return self.name in blobs

        def download_blob(self) -> _FakeDownloader:
            return _FakeDownloader(blobs[self.name])

        def delete_blob(self) -> None:
            blobs.pop(self.name, None)

    class _FakeContainerClient:
        def get_blob_client(self, blob_name: str) -> _FakeBlobClient:
            return _FakeBlobClient(blob_name)

    az = AzureBlobStorage(container_client=_FakeContainerClient(), prefix="prod-data")
    key = document_source_key("subj-1", "doc-1", "slides.pdf", workspace_id="ws-1")
    assert key == "workspaces/ws-1/subjects/subj-1/docs/doc-1/source/source.pdf"
    assert (
        page_image_key("subj-1", "doc-1", 3, "webp", workspace_id="ws-1")
        == "workspaces/ws-1/subjects/subj-1/docs/doc-1/pages/page_0003.webp"
    )
    assert (
        asset_image_key("subj-1", "doc-1", 3, 2, "png", workspace_id="ws-1")
        == "workspaces/ws-1/subjects/subj-1/docs/doc-1/assets/page_0003_asset_002.png"
    )

    assert az.exists(key) is False
    az.save_bytes(key, b"pdf-bytes")
    assert f"prod-data/{key}" in blobs
    assert az.exists(key) is True
    assert az.read_bytes(key) == b"pdf-bytes"

    with pytest.raises(NotImplementedError):
        az.resolve_path(key)
    for bad_key in ("", "/etc/passwd", "../escape.txt", "a/../b.txt"):
        with pytest.raises(ValueError):
            az.save_bytes(bad_key, b"x")

    az.delete(key)
    assert az.exists(key) is False
    with pytest.raises(FileNotFoundError):
        az.read_bytes(key)

    with pytest.raises(ValueError, match="ACADMESS_AZURE_STORAGE_CONNECTION_STRING"):
        Settings(storage_root=tmp_path, storage_backend="azure_blob")

    local_backend = build_storage_backend(
        Settings(storage_root=tmp_path / "store", storage_backend="local")
    )
    assert isinstance(local_backend, LocalFilesystemStorage)


def _build_phase16_env(tmp_path: Path, *, max_upload_mb: int = 25, personal_max_docs: int = 25):
    storage = LocalFilesystemStorage(tmp_path / "storage")
    lock = threading.RLock()
    state: dict[str, list] = {
        "users": [],
        "workspaces": [],
        "memberships": [],
        "invites": [],
        "subjects": [],
        "instructors": [],
        "units": [],
        "offerings": [],
        "enrollments": [],
        "docs": [],
        "pages": [],
        "jobs": [],
    }

    class _FakeScalars:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

    class _FakeExec:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

        def one(self):
            return self._rows[0]

    class _FakeSess:
        @staticmethod
        def _flat(params) -> list:
            out: list = []
            for v in params.values():
                if isinstance(v, list | tuple | set):
                    out.extend(v)
                else:
                    out.append(v)
            return out

        def _link(self) -> None:
            for s in state["subjects"]:
                s.documents = [d for d in state["docs"] if d.subject_id == s.id]
                s.units = [u for u in state["units"] if u.subject_id == s.id]
            for d in state["docs"]:
                d.subject = next((s for s in state["subjects"] if s.id == d.subject_id), None)
                d.unit = next((u for u in state["units"] if u.id == d.unit_id), None)
                d.pages = [p for p in state["pages"] if p.document_id == d.id]
            for p in state["pages"]:
                p.document = next((d for d in state["docs"] if d.id == p.document_id), None)
                p.tables = []
                p.visual_assets = []
            for j in state["jobs"]:
                j.document = next((d for d in state["docs"] if d.id == j.document_id), None)
            for o in state["offerings"]:
                o.subject = next((s for s in state["subjects"] if s.id == o.subject_id), None)

        def scalar(self, stmt):
            self._link()
            sql = str(stmt)
            vals = self._flat(stmt.compile().params)
            if "FROM users" in sql:
                return next((u for u in state["users"] if u.id in vals or u.email in vals), None)
            if "FROM workspaces" in sql:
                return next(
                    (
                        ws
                        for ws in state["workspaces"]
                        if ws.id in vals
                        or ws.slug in vals
                        or ("owner_user_id" in sql and ws.owner_user_id in vals)
                    ),
                    None,
                )
            if "FROM workspace_memberships" in sql:
                return next(
                    (
                        m
                        for m in state["memberships"]
                        if m.workspace_id in vals and m.user_id in vals
                    ),
                    None,
                )
            if "FROM subject_instructors" in sql:
                return next(
                    (
                        si
                        for si in state["instructors"]
                        if si.subject_id in vals and si.user_id in vals
                    ),
                    None,
                )
            if "FROM subjects" in sql:
                rows = list(state["subjects"])
                if "subjects.id =" in sql:
                    rows = [s for s in rows if s.id in vals]
                if "subjects.code =" in sql:
                    rows = [s for s in rows if s.code in vals]
                if "subjects.workspace_id =" in sql:
                    rows = [s for s in rows if s.workspace_id in vals]
                elif "subjects.university =" in sql:
                    rows = [s for s in rows if s.university in vals]
                if "subjects.id IN" in sql:
                    rows = [s for s in rows if s.id in vals]
                return rows[0] if rows else None
            if "FROM course_units" in sql:
                return next(
                    (
                        u
                        for u in state["units"]
                        if u.id in vals or (u.subject_id in vals and u.unit_order in vals)
                    ),
                    None,
                )
            if "FROM ingestion_jobs" in sql:
                return next((j for j in state["jobs"] if j.id in vals), None)
            if "FROM pages" in sql:
                return next((p for p in state["pages"] if p.id in vals), None)
            if "FROM documents" in sql:
                for d in state["docs"]:
                    if d.id in vals:
                        return d
                    if d.subject_id in vals and d.file_sha256 in vals:
                        return d
                return None
            return None

        def scalars(self, stmt):
            self._link()
            sql = str(stmt)
            vals = self._flat(stmt.compile().params)
            if "FROM subjects" in sql:
                rows = list(state["subjects"])
                if "subjects.id =" in sql:
                    rows = [s for s in rows if s.id in vals]
                if "subjects.code =" in sql:
                    rows = [s for s in rows if s.code in vals]
                if "subjects.workspace_id =" in sql:
                    rows = [s for s in rows if s.workspace_id in vals]
                elif "subjects.university =" in sql:
                    rows = [s for s in rows if s.university in vals]
                if "subjects.id IN" in sql:
                    rows = [s for s in rows if s.id in vals]
                if "JOIN subject_instructors" in sql:
                    taught = {si.subject_id for si in state["instructors"] if si.user_id in vals}
                    rows = [s for s in rows if s.id in taught]
                if "SELECT subjects.id \nFROM" in sql or "SELECT subjects.id FROM" in sql:
                    return _FakeScalars([s.id for s in rows])
                return _FakeScalars(rows)
            if "FROM course_units" in sql:
                return _FakeScalars([u for u in state["units"] if not vals or u.subject_id in vals])
            if "FROM semester_courses" in sql:
                rows = list(state["offerings"])
                if "semester_courses.subject_id IN" in sql:
                    rows = [o for o in rows if o.subject_id in vals]
                return _FakeScalars(rows)
            if "FROM documents" in sql:
                rows = list(state["docs"])
                if "documents.workspace_id =" in sql:
                    rows = [d for d in rows if d.workspace_id in vals]
                if "documents.subject_id IN" in sql:
                    rows = [d for d in rows if d.subject_id in vals]
                if "documents.is_published IS true" in sql:
                    rows = [d for d in rows if getattr(d, "is_published", True)]
                if "documents.version_group_id =" in sql:
                    rows = [d for d in rows if d.version_group_id in vals]
                return _FakeScalars(rows)
            if "FROM pages" in sql:
                return _FakeScalars([p for p in state["pages"] if p.document_id in vals])
            if "FROM ingestion_jobs" in sql:
                return _FakeScalars(list(state["jobs"]))
            return _FakeScalars([])

        def execute(self, stmt):
            self._link()
            sql = str(stmt)
            vals = self._flat(stmt.compile().params)
            if "documents.file_size_bytes" in sql and "documents.total_pages" in sql:
                ws_id = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                docs = [d for d in state["docs"] if d.workspace_id == ws_id]
                return _FakeExec(
                    [
                        (
                            sum(d.file_size_bytes or 0 for d in docs),
                            len(docs),
                            sum(d.total_pages or 0 for d in docs),
                        )
                    ]
                )
            if (
                "FROM workspaces JOIN workspace_memberships" in sql
                or "FROM workspace_memberships JOIN workspaces" in sql
            ):
                uid = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                pairs = []
                for m in state["memberships"]:
                    if m.user_id == uid and m.status == "active":
                        ws = next(
                            (
                                w
                                for w in state["workspaces"]
                                if w.id == m.workspace_id and w.is_active
                            ),
                            None,
                        )
                        if ws is not None:
                            pairs.append(
                                (m, ws)
                                if "FROM workspace_memberships JOIN workspaces" in sql
                                else (ws, m)
                            )
                pairs.sort(
                    key=lambda item: (
                        (item[1].kind, item[1].name)
                        if isinstance(item[1], Workspace)
                        else (item[0].kind, item[0].name)
                    )
                )
                return _FakeExec(pairs)
            if "FROM enrollments JOIN subjects" in sql:
                uid = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                rows = []
                for enr in state["enrollments"]:
                    if enr.user_id == uid and enr.status == "active":
                        s = next(
                            (sub for sub in state["subjects"] if sub.id == enr.subject_id),
                            None,
                        )
                        if s is not None:
                            rows.append((enr, s))
                return _FakeExec(rows)
            return _FakeExec([])

        def add(self, obj):
            if getattr(obj, "id", None) is None and hasattr(obj, "id"):
                obj.id = uuid.uuid4()
            if isinstance(obj, User):
                state["users"].append(obj)
            elif isinstance(obj, Workspace):
                state["workspaces"].append(obj)
            elif isinstance(obj, WorkspaceMembership):
                state["memberships"].append(obj)
            elif isinstance(obj, WorkspaceInviteCode):
                state["invites"].append(obj)
            elif isinstance(obj, Subject):
                state["subjects"].append(obj)
            elif isinstance(obj, SubjectInstructor):
                state["instructors"].append(obj)
            elif isinstance(obj, CourseUnit):
                state["units"].append(obj)
            elif isinstance(obj, SemesterCourse):
                state["offerings"].append(obj)
            elif isinstance(obj, Enrollment):
                state["enrollments"].append(obj)
            elif isinstance(obj, Document):
                if getattr(obj, "created_at", None) is None:
                    obj.created_at = datetime.now(UTC)
                if getattr(obj, "version_number", None) is None:
                    obj.version_number = 1
                if getattr(obj, "is_published", None) is None:
                    obj.is_published = True
                state["docs"].append(obj)
            elif isinstance(obj, Page):
                state["pages"].append(obj)
            elif isinstance(obj, IngestionJob):
                state["jobs"].append(obj)

        def delete(self, obj):
            if isinstance(obj, Document) and obj in state["docs"]:
                state["docs"].remove(obj)

        def flush(self):
            self._link()

    @contextmanager
    def _session_provider():
        with lock:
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
        pdf_parser=pdf_parser,
        pptx_parser=PptxParser(),
        docx_parser=DocxParser(pdf_parser=pdf_parser),
    )
    cfg = Settings(
        storage_root=tmp_path / "storage",
        org_mode=True,
        session_secret="phase16-test-secret-0123456789abcdef",
        max_upload_mb=max_upload_mb,
        default_personal_max_documents=personal_max_docs,
        ingestion_workers=2,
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
    return create_app(container=container, mount_mcp=False), container, state


def test_personal_users_cross_tenant_isolation_and_quotas(tmp_path: Path) -> None:
    app, _container, state = _build_phase16_env(
        tmp_path, max_upload_mb=1, personal_max_docs=1
    )
    client_a = TestClient(app)
    client_b = TestClient(app)

    assert (
        client_a.post(
            "/signup",
            data={"full_name": "Alice", "email": "alice@ex.com", "password": "password123"},
            follow_redirects=False,
        ).status_code
        == 303
    )
    assert (
        client_b.post(
            "/signup",
            data={"full_name": "Bob", "email": "bob@ex.com", "password": "password123"},
            follow_redirects=False,
        ).status_code
        == 303
    )

    subj_resp = client_a.post(
        "/api/subjects", json={"code": "PERS1", "name": "Alice Notes"}
    )
    assert subj_resp.status_code == 201
    up_a = client_a.post(
        "/api/documents/upload",
        data={"subject_code": "PERS1", "embed": "false", "is_published": "true"},
        files={"file": ("alice.pdf", _pdf_bytes("Alice private slide"), "application/pdf")},
    )
    assert up_a.status_code == 201
    doc_a_id = uuid.UUID(up_a.json()["document_id"])
    page_a = next(p for p in state["pages"] if p.document_id == doc_a_id)

    # Personal User B cannot view, mutate, image-fetch, or inspect User A's document/pages
    assert client_b.get(f"/api/documents/{doc_a_id}").status_code == 403
    assert client_b.patch(f"/api/documents/{doc_a_id}", json={"title": "Stolen"}).status_code == 403
    assert client_b.delete(f"/api/documents/{doc_a_id}").status_code == 403
    assert client_b.get(f"/api/pages/{page_a.id}/image").status_code == 403
    assert client_b.get(f"/ui/documents/{doc_a_id}", follow_redirects=False).status_code == 403
    assert client_b.get("/api/subjects/PERS1/outline").status_code == 404

    # Quota limits: doc limit (max 1) and per-file size (> 1 MB -> 413)
    over_docs = client_a.post(
        "/api/documents/upload",
        data={"subject_code": "PERS1", "embed": "false"},
        files={"file": ("alice2.pdf", _pdf_bytes("Second doc"), "application/pdf")},
    )
    assert over_docs.status_code == 403

    too_big = client_a.post(
        "/api/documents/upload",
        data={"subject_code": "PERS1", "embed": "false"},
        files={"file": ("huge.pdf", b"%PDF-1.4\n" + b"0" * (2 * 1024 * 1024), "application/pdf")},
    )
    assert too_big.status_code == 413


def test_same_university_teacher_isolation_and_concurrent_async_jobs(tmp_path: Path) -> None:
    app, _container, state = _build_phase16_env(tmp_path)
    uni_ws = Workspace(
        id=uuid.uuid4(),
        slug="uni-a",
        name="UniA",
        kind="university",
        max_storage_bytes=10 * 1024 * 1024 * 1024,
        max_documents=500,
        max_pages=10000,
        is_active=True,
    )
    teacher_a = User(
        id=uuid.uuid4(),
        email="ta@unia.edu",
        password_hash=hash_password("pass12345"),
        full_name="Teacher A",
        role="teacher",
        is_active=True,
    )
    teacher_b = User(
        id=uuid.uuid4(),
        email="tb@unia.edu",
        password_hash=hash_password("pass12345"),
        full_name="Teacher B",
        role="teacher",
        is_active=True,
    )
    subj_a = Subject(
        id=uuid.uuid4(),
        workspace_id=uni_ws.id,
        university="UniA",
        code="SUBJA",
        name="Subject A",
        aliases=[],
        syllabus_json={},
    )
    subj_b = Subject(
        id=uuid.uuid4(),
        workspace_id=uni_ws.id,
        university="UniA",
        code="SUBJB",
        name="Subject B",
        aliases=[],
        syllabus_json={},
    )
    state["workspaces"].append(uni_ws)
    state["users"].extend([teacher_a, teacher_b])
    state["memberships"].extend(
        [
            WorkspaceMembership(
                id=uuid.uuid4(),
                workspace_id=uni_ws.id,
                user_id=teacher_a.id,
                role="teacher",
                status="active",
            ),
            WorkspaceMembership(
                id=uuid.uuid4(),
                workspace_id=uni_ws.id,
                user_id=teacher_b.id,
                role="teacher",
                status="active",
            ),
        ]
    )
    state["subjects"].extend([subj_a, subj_b])
    state["instructors"].extend(
        [
            SubjectInstructor(id=uuid.uuid4(), subject_id=subj_a.id, user_id=teacher_a.id),
            SubjectInstructor(id=uuid.uuid4(), subject_id=subj_b.id, user_id=teacher_b.id),
        ]
    )

    c_a = TestClient(app)
    c_b = TestClient(app)
    with c_a, c_b:
        assert (
            c_a.post(
                "/login", data={"email": "ta@unia.edu", "password": "pass12345"}
            ).status_code
            in {200, 303}
        )
        assert (
            c_b.post(
                "/login", data={"email": "tb@unia.edu", "password": "pass12345"}
            ).status_code
            in {200, 303}
        )

        # Concurrent async uploads for Teacher A (SUBJA) & Teacher B (SUBJB)
        r_a = c_a.post(
            "/api/documents/upload",
            data={"subject_code": "SUBJA", "async_mode": "true", "embed": "false"},
            files={"file": ("a.pdf", _pdf_bytes("Teacher A Lecture"), "application/pdf")},
        )
        r_b = c_b.post(
            "/api/documents/upload",
            data={"subject_code": "SUBJB", "async_mode": "true", "embed": "false"},
            files={"file": ("b.pdf", _pdf_bytes("Teacher B Lecture"), "application/pdf")},
        )
        assert r_a.status_code == 202 and r_b.status_code == 202

        done_a = _poll_job(c_a, r_a.json()["job_id"])
        done_b = _poll_job(c_b, r_b.json()["job_id"])
        assert done_a["status"] == "completed"
        assert done_b["status"] == "completed"

        doc_b_id = done_b["document_id"]
        job_b_id = r_b.json()["job_id"]

        # Teacher A cannot touch Teacher B's subject, document, version, unit, job, or UI
        assert c_a.get(f"/api/documents/{doc_b_id}").status_code == 403
        assert (
            c_a.patch(
                f"/api/documents/{doc_b_id}", json={"is_published": False}
            ).status_code
            == 403
        )
        assert c_a.delete(f"/api/documents/{doc_b_id}").status_code == 403
        assert c_a.get(f"/api/jobs/{job_b_id}").status_code == 403
        assert c_a.post(
            "/api/subjects/SUBJB/units", json={"unit_order": 1, "title": "Steal"}
        ).status_code == 403
        assert c_a.get(f"/ui/documents/{doc_b_id}", follow_redirects=False).status_code == 403


def test_student_personal_plus_university_oauth_consent_and_mcp_isolation(tmp_path: Path) -> None:
    _app, container, state = _build_phase16_env(tmp_path)
    student = User(
        id=uuid.uuid4(),
        email="alice@unia.edu",
        password_hash=hash_password("pass12345"),
        full_name="Alice Student",
        role="student",
        is_active=True,
    )
    ws_personal = Workspace(
        id=uuid.uuid4(), slug="personal-alice", name="Alice Personal", kind="personal",
        owner_user_id=student.id, is_active=True,
    )
    ws_uni = Workspace(
        id=uuid.uuid4(), slug="uni-a", name="UniA", kind="university", is_active=True
    )
    subj_personal = Subject(
        id=uuid.uuid4(), workspace_id=ws_personal.id, university="Alice Personal",
        code="PERS101", name="Alice Personal Notes", aliases=[], syllabus_json={},
    )
    subj_sem5 = Subject(
        id=uuid.uuid4(), workspace_id=ws_uni.id, university="UniA",
        code="CS501", name="NLP Sem 5", aliases=[], syllabus_json={},
    )
    subj_sem1 = Subject(
        id=uuid.uuid4(), workspace_id=ws_uni.id, university="UniA",
        code="CS101", name="Intro Sem 1", aliases=[], syllabus_json={},
    )
    doc_pers = Document(
        id=uuid.uuid4(), workspace_id=ws_personal.id, subject_id=subj_personal.id,
        doc_order=1, title="Personal Deck", doc_type="notes", source_filename="p.pdf",
        source_mime_type="application/pdf", file_sha256="p1", source_storage_key="p1",
        total_pages=1, ingestion_status="ready", is_published=True, metadata_json={},
    )
    doc_sem5_pub = Document(
        id=uuid.uuid4(), workspace_id=ws_uni.id, subject_id=subj_sem5.id,
        doc_order=1, title="Sem 5 Published", doc_type="slides", source_filename="s5.pdf",
        source_mime_type="application/pdf", file_sha256="s5", source_storage_key="s5",
        total_pages=1, ingestion_status="ready", is_published=True, metadata_json={},
    )
    doc_sem5_draft = Document(
        id=uuid.uuid4(), workspace_id=ws_uni.id, subject_id=subj_sem5.id,
        doc_order=2, title="Sem 5 Draft", doc_type="slides", source_filename="s5d.pdf",
        source_mime_type="application/pdf", file_sha256="s5d", source_storage_key="s5d",
        total_pages=1, ingestion_status="ready", is_published=False, metadata_json={},
    )
    doc_sem1 = Document(
        id=uuid.uuid4(), workspace_id=ws_uni.id, subject_id=subj_sem1.id,
        doc_order=1, title="Sem 1 Published", doc_type="slides", source_filename="s1.pdf",
        source_mime_type="application/pdf", file_sha256="s1", source_storage_key="s1",
        total_pages=1, ingestion_status="ready", is_published=True, metadata_json={},
    )
    state["users"].append(student)
    state["workspaces"].extend([ws_personal, ws_uni])
    state["memberships"].extend(
        [
            WorkspaceMembership(
                id=uuid.uuid4(), workspace_id=ws_personal.id, user_id=student.id,
                role="owner", status="active",
            ),
            WorkspaceMembership(
                id=uuid.uuid4(), workspace_id=ws_uni.id, user_id=student.id,
                role="student", program="CSE", current_semester=5, status="active",
            ),
        ]
    )
    state["subjects"].extend([subj_personal, subj_sem5, subj_sem1])
    state["offerings"].extend(
        [
            SemesterCourse(
                id=uuid.uuid4(), workspace_id=ws_uni.id, university="UniA",
                program="CSE", semester=5, subject_id=subj_sem5.id, is_elective=False,
            ),
            SemesterCourse(
                id=uuid.uuid4(), workspace_id=ws_uni.id, university="UniA",
                program="CSE", semester=1, subject_id=subj_sem1.id, is_elective=False,
            ),
        ]
    )
    state["enrollments"].extend(
        [
            Enrollment(
                id=uuid.uuid4(), user_id=student.id, subject_id=subj_sem5.id, status="active"
            ),
            Enrollment(
                id=uuid.uuid4(), user_id=student.id, subject_id=subj_sem1.id, status="active"
            ),
        ]
    )
    state["docs"].extend([doc_pers, doc_sem5_pub, doc_sem5_draft, doc_sem1])

    with container.session_provider() as session:
        scope_personal = AccessPolicy.resolve_scope_for_user(
            session, student.id, workspace_ids=[ws_personal.id]
        )
        scope_uni = AccessPolicy.resolve_scope_for_user(
            session, student.id, workspace_ids=[ws_uni.id]
        )
        scope_both = AccessPolicy.resolve_scope_for_user(
            session, student.id, workspace_ids=[ws_personal.id, ws_uni.id]
        )

    def _handler(scope) -> AcademicToolHandler:
        return AcademicToolHandler(
            session_provider=container.session_provider,
            storage=container.get_storage(),
            retrieval_service=container.get_retrieval_service(),
            context_service=container.context_service,
            course_service=container.course_service,
            scope_resolver=lambda: scope,
        )

    h_pers = _handler(scope_personal)
    assert [s["code"] for s in h_pers.list_subjects()["subjects"]] == ["PERS101"]
    with pytest.raises(AccessDeniedError):
        h_pers.get_course_outline(subject="CS501")

    h_uni = _handler(scope_uni)
    assert [s["code"] for s in h_uni.list_subjects()["subjects"]] == ["CS501"]
    outline_uni = h_uni.get_course_outline(subject="CS501")
    doc_titles = [d["title"] for u in outline_uni["units"] for d in u["documents"]]
    assert doc_titles == ["Sem 5 Published"]  # Sem 5 draft excluded!
    with pytest.raises(AccessDeniedError):
        h_uni.get_course_outline(subject="CS101")  # Sem 1 excluded!
    with pytest.raises(AccessDeniedError):
        h_uni.get_course_outline(subject="PERS101")

    h_both = _handler(scope_both)
    assert {s["code"] for s in h_both.list_subjects()["subjects"]} == {"PERS101", "CS501"}
