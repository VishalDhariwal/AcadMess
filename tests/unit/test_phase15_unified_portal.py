"""Unit and E2E tests for Phase 15 Unified Web Portal (Personal + University Workspaces)."""

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import fitz
from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import WORKSPACE_COOKIE_NAME, ApiContainer
from acadmess.auth.admin_sessions import ADMIN_COOKIE_NAME
from acadmess.auth.passwords import hash_password
from acadmess.config import Settings
from acadmess.db.models import (
    CourseUnit,
    Document,
    Enrollment,
    IngestionJob,
    OAuthClient,
    OAuthToken,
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


def _build_portal_env(tmp_path: Path):
    storage = LocalFilesystemStorage(tmp_path / "storage")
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
        "oauth_clients": [],
        "oauth_tokens": [],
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
        def _link_subject_docs(self):
            for s in state["subjects"]:
                s.documents = [d for d in state["docs"] if d.subject_id == s.id]
                s.units = [u for u in state["units"] if u.subject_id == s.id]
            for d in state["docs"]:
                d.subject = next((s for s in state["subjects"] if s.id == d.subject_id), None)
                d.unit = next((u for u in state["units"] if u.id == d.unit_id), None)
                d.pages = [p for p in state["pages"] if p.document_id == d.id]
            for o in state["offerings"]:
                o.subject = next((s for s in state["subjects"] if s.id == o.subject_id), None)

        def scalar(self, stmt):
            self._link_subject_docs()
            sql = str(stmt)
            params = stmt.compile().params
            vals = list(params.values())
            if "FROM users" in sql:
                for u in state["users"]:
                    if u.id in vals or u.email in vals:
                        return u
                return None
            if "FROM workspaces" in sql:
                for ws in state["workspaces"]:
                    if (
                        ws.id in vals
                        or ws.slug in vals
                        or ("owner_user_id" in sql and ws.owner_user_id in vals)
                    ):
                        return ws
                return None
            if "FROM workspace_memberships" in sql:
                for m in state["memberships"]:
                    if m.workspace_id in vals and m.user_id in vals:
                        return m
                return None
            if "FROM workspace_invite_codes" in sql:
                for inv in state["invites"]:
                    if inv.code in vals or inv.id in vals:
                        return inv
                return None
            if "FROM subject_instructors" in sql:
                for si in state["instructors"]:
                    if si.subject_id in vals and si.user_id in vals:
                        return si
                return None
            if "FROM enrollments" in sql:
                for enr in state["enrollments"]:
                    if enr.user_id in vals and enr.subject_id in vals:
                        return enr
                return None
            if "FROM subjects" in sql:
                for s in state["subjects"]:
                    if s.id in vals:
                        return s
                    if s.code in vals and (s.workspace_id in vals or s.university in vals):
                        return s
                return None
            if "FROM semester_courses" in sql:
                for o in state["offerings"]:
                    if o.id in vals or (
                        o.program in vals and o.semester in vals and o.subject_id in vals
                    ):
                        return o
                return None
            if "FROM course_units" in sql:
                for u in state["units"]:
                    if u.id in vals or (u.subject_id in vals and u.unit_order in vals):
                        return u
                return None
            if "FROM documents" in sql:
                for d in state["docs"]:
                    if d.id in vals:
                        return d
                    if d.subject_id in vals and d.file_sha256 in vals:
                        return d
                return None
            return None

        def scalars(self, stmt):
            self._link_subject_docs()
            sql = str(stmt)
            params = stmt.compile().params
            vals: list = []
            for v in params.values():
                if isinstance(v, list | tuple | set):
                    vals.extend(v)
                else:
                    vals.append(v)
            if "FROM oauth_tokens" in sql:
                rows = list(state["oauth_tokens"])
                if "oauth_tokens.user_id =" in sql:
                    rows = [row for row in rows if row.user_id in vals]
                if "oauth_tokens.client_id =" in sql:
                    rows = [row for row in rows if row.client_id in vals]
                rows = [row for row in rows if not row.revoked]
                return _FakeScalars(rows)
            if "FROM oauth_clients" in sql:
                return _FakeScalars(
                    [row for row in state["oauth_clients"] if row.client_id in vals]
                )
            if "FROM subjects" in sql:
                rows = list(state["subjects"])
                if "subjects.code =" in sql:
                    rows = [s for s in rows if s.code in vals]
                if "subjects.workspace_id =" in sql:
                    rows = [s for s in rows if s.workspace_id in vals]
                elif "subjects.university =" in sql:
                    rows = [s for s in rows if s.university in vals]
                if "JOIN subject_instructors" in sql:
                    taught_ids = {
                        si.subject_id for si in state["instructors"] if si.user_id in vals
                    }
                    rows = [s for s in rows if s.id in taught_ids]
                if "SELECT subjects.id \nFROM" in sql or "SELECT subjects.id FROM" in sql:
                    return _FakeScalars([s.id for s in rows])
                return _FakeScalars(rows)
            if "FROM course_units" in sql:
                rows = [u for u in state["units"] if not vals or u.subject_id in vals]
                return _FakeScalars(rows)
            if "FROM semester_courses" in sql:
                rows = list(state["offerings"])
                if "semester_courses.workspace_id =" in sql:
                    rows = [o for o in rows if o.workspace_id in vals]
                if "semester_courses.university =" in sql:
                    rows = [o for o in rows if o.university in vals]
                if "semester_courses.program =" in sql:
                    rows = [o for o in rows if o.program in vals]
                if "semester_courses.semester =" in sql:
                    rows = [o for o in rows if o.semester in vals]
                if "semester_courses.subject_id IN" in sql:
                    rows = [o for o in rows if o.subject_id in vals]
                return _FakeScalars(rows)
            if "FROM enrollments" in sql:
                return _FakeScalars([e for e in state["enrollments"] if e.user_id in vals])
            if "FROM workspace_invite_codes" in sql:
                return _FakeScalars(
                    [inv for inv in state["invites"] if inv.workspace_id in vals]
                )
            if "FROM documents" in sql:
                rows = list(state["docs"])
                if "documents.workspace_id =" in sql:
                    rows = [d for d in rows if d.workspace_id in vals]
                if "documents.subject_id IN" in sql:
                    rows = [d for d in rows if d.subject_id in vals]
                elif "documents.subject_id =" in sql:
                    rows = [d for d in rows if d.subject_id in vals]
                if "documents.is_published IS true" in sql:
                    rows = [d for d in rows if getattr(d, "is_published", True)]
                if "documents.version_group_id =" in sql:
                    rows = [d for d in rows if d.version_group_id in vals]
                if "documents.previous_version_id =" in sql:
                    rows = [d for d in rows if d.previous_version_id in vals]
                return _FakeScalars(rows)
            return _FakeScalars([])

        def execute(self, stmt):
            self._link_subject_docs()
            sql = str(stmt)
            params = stmt.compile().params
            vals = list(params.values())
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
            if "FROM workspaces JOIN workspace_memberships" in sql:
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
                            pairs.append((ws, m))
                pairs.sort(key=lambda item: (item[0].kind, item[0].name))
                return _FakeExec(pairs)
            if "FROM workspace_memberships JOIN users" in sql:
                ws_id = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                rows = []
                for m in state["memberships"]:
                    if m.workspace_id == ws_id:
                        u = next((usr for usr in state["users"] if usr.id == m.user_id), None)
                        if u is not None:
                            rows.append((m, u))
                return _FakeExec(rows)
            if "FROM subject_instructors JOIN subjects JOIN users" in sql:
                ws_id = next((v for v in vals if isinstance(v, uuid.UUID)), None)
                rows = []
                for si in state["instructors"]:
                    s = next((sub for sub in state["subjects"] if sub.id == si.subject_id), None)
                    u = next((usr for usr in state["users"] if usr.id == si.user_id), None)
                    if s is not None and u is not None and s.workspace_id == ws_id:
                        rows.append((si, s, u))
                return _FakeExec(rows)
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
                if getattr(obj, "max_storage_bytes", None) is None:
                    obj.max_storage_bytes = 104857600
                if getattr(obj, "max_documents", None) is None:
                    obj.max_documents = 25
                if getattr(obj, "max_pages", None) is None:
                    obj.max_pages = 1000
                state["workspaces"].append(obj)
            elif isinstance(obj, WorkspaceMembership):
                state["memberships"].append(obj)
            elif isinstance(obj, WorkspaceInviteCode):
                state["invites"].append(obj)
            elif isinstance(obj, OAuthClient):
                state["oauth_clients"].append(obj)
            elif isinstance(obj, OAuthToken):
                state["oauth_tokens"].append(obj)
            elif isinstance(obj, Subject):
                state["subjects"].append(obj)
            elif isinstance(obj, SubjectInstructor):
                state["instructors"].append(obj)
            elif isinstance(obj, CourseUnit):
                state["units"].append(obj)
            elif isinstance(obj, SemesterCourse):
                obj.subject = next((s for s in state["subjects"] if s.id == obj.subject_id), None)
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
                obj.subject = next((s for s in state["subjects"] if s.id == obj.subject_id), None)
                state["docs"].append(obj)
            elif isinstance(obj, Page):
                state["pages"].append(obj)
            elif isinstance(obj, IngestionJob):
                state["jobs"].append(obj)

        def delete(self, obj):
            if isinstance(obj, Document) and obj in state["docs"]:
                state["docs"].remove(obj)
            elif isinstance(obj, SubjectInstructor) and obj in state["instructors"]:
                state["instructors"].remove(obj)
            elif isinstance(obj, SemesterCourse) and obj in state["offerings"]:
                state["offerings"].remove(obj)

        def flush(self):
            self._link_subject_docs()

    @contextmanager
    def _session_provider():
        snapshot = {k: list(v) for k, v in state.items()}
        try:
            yield _FakeSess()
        except Exception:
            for k, v in snapshot.items():
                state[k][:] = v
            raise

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
        session_secret="phase15-test-secret-0123456789abcdef",
        public_base_url="https://acadmess.example.com",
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
    app = create_app(container=container, mount_mcp=False)
    return app, state


def test_signup_login_personal_workspace_and_isolation(tmp_path: Path) -> None:
    app, state = _build_portal_env(tmp_path)
    client_a = TestClient(app)
    client_b = TestClient(app)

    # Landing is public; the authenticated dashboard redirects to /login.
    assert client_a.get("/").status_code == 200
    assert client_a.get("/app", follow_redirects=False).headers["location"] == (
        "/login?next=%2Fapp"
    )
    assert "Create your account" in client_a.get("/signup").text

    # User A signs up -> automatically gets a private Personal Workspace
    signup_a = client_a.post(
        "/signup",
        data={
            "full_name": "Alice Learner",
            "email": "alice@example.com",
            "password": "password123",
            "invite_code": "",
        },
        follow_redirects=False,
    )
    assert signup_a.status_code == 303
    assert ADMIN_COOKIE_NAME in signup_a.cookies
    assert WORKSPACE_COOKIE_NAME in signup_a.cookies
    assert len(state["workspaces"]) == 1
    assert state["workspaces"][0].kind == "personal"

    # Portal renders Personal Workspace SaaS Dashboard, quota card, and separate routes
    dash_a = client_a.get("/app")
    assert dash_a.status_code == 200
    assert "Welcome back, Alice" in dash_a.text
    assert '<details class="account-menu">' in dash_a.text
    assert "REST API Docs" not in dash_a.text
    assert 'class="ws-picker"' not in dash_a.text
    assert "/ 100 MB" in dash_a.text
    assert "Connect LLM" in dash_a.text
    assert "Semester Curriculum" not in dash_a.text
    assert client_a.get("/ui/curriculum").status_code == 403
    assert client_a.get("/ui/members").status_code == 403
    assert client_a.get("/ui/invites").status_code == 403

    conn_a = client_a.get("/ui/connect")
    assert conn_a.status_code == 200
    assert "Connect your AI assistants" in conn_a.text
    assert "https://acadmess.example.com/mcp/" in conn_a.text
    assert "ChatGPT" in conn_a.text and "Claude" in conn_a.text
    assert "Active workspace" in conn_a.text
    assert "choose specific workspace(s)" in conn_a.text
    assert "Not connected" in conn_a.text
    assert "Join a University Semester with Invite Code" not in conn_a.text
    assert 'id="connect-join-form"' not in conn_a.text

    # User A creates personal subject and uploads a PDF
    subj_a = client_a.post("/api/subjects", json={"code": "ML101", "name": "My ML Notes"})
    assert subj_a.status_code == 201
    assert [s["code"] for s in client_a.get("/api/subjects").json()] == ["ML101"]
    up_a = client_a.post(
        "/api/documents/upload",
        data={"subject_code": "ML101", "is_published": "true", "embed": "false"},
        files={"file": ("notes.pdf", _pdf_bytes("Personal ML lecture notes"), "application/pdf")},
    )
    assert up_a.status_code == 201
    doc_a_id = up_a.json()["document_id"]

    # Personal owners cannot access university curriculum APIs
    assert client_a.get("/api/curriculum").status_code == 403
    assert (
        client_a.post(
            "/api/curriculum",
            json={
                "university": "X",
                "program": "CSE",
                "semester": 5,
                "subject_code": "ML101",
            },
        ).status_code
        == 403
    )

    # User B signs up -> completely isolated from User A's subject & document
    signup_b = client_b.post(
        "/signup",
        data={
            "full_name": "Bob Learner",
            "email": "bob@example.com",
            "password": "password123",
        },
        follow_redirects=False,
    )
    assert signup_b.status_code == 303
    assert client_b.get("/api/subjects").json() == []
    assert client_b.get(f"/api/documents/{doc_a_id}").status_code == 403
    assert client_b.get(f"/ui/documents/{doc_a_id}", follow_redirects=False).status_code == 403

    # Logout clears session & blocks subsequent API calls
    out = client_a.get("/logout", follow_redirects=False)
    assert out.status_code == 303
    assert out.headers["location"] == "/login"
    assert client_a.get("/api/subjects").status_code == 401


def test_connection_status_and_revoke_are_user_scoped(tmp_path: Path) -> None:
    app, state = _build_portal_env(tmp_path)
    alice = TestClient(app)
    bob = TestClient(app)
    for client, name, email in (
        (alice, "Alice", "alice-connect@example.com"),
        (bob, "Bob", "bob-connect@example.com"),
    ):
        response = client.post(
            "/signup",
            data={"full_name": name, "email": email, "password": "password123"},
            follow_redirects=False,
        )
        assert response.status_code == 303

    alice_user = next(user for user in state["users"] if user.email == "alice-connect@example.com")
    alice_workspace = next(
        workspace for workspace in state["workspaces"] if workspace.owner_user_id == alice_user.id
    )
    client_id = "chatgpt-test-client"
    state["oauth_clients"].append(
        OAuthClient(client_id=client_id, client_info_json={"client_name": "ChatGPT"})
    )
    token = OAuthToken(
        token_hash="hashed-access-token",
        refresh_token_hash="hashed-refresh-token",
        client_id=client_id,
        user_id=alice_user.id,
        scopes_json=["mcp"],
        authorized_workspace_ids_json=[str(alice_workspace.id)],
        expires_at=datetime.now(UTC) + timedelta(days=1),
        revoked=False,
    )
    state["oauth_tokens"].append(token)

    connected_page = alice.get("/ui/connect")
    assert connected_page.status_code == 200
    assert 'data-client-id="chatgpt-test-client"' in connected_page.text
    assert "Authorized" in connected_page.text
    assert alice_workspace.name.replace("'", "&#x27;") in connected_page.text

    # A different signed-in user cannot disconnect another user's OAuth grant.
    denied = bob.post(f"/api/oauth/connections/{client_id}/revoke")
    assert denied.status_code == 404
    assert token.revoked is False

    revoked = alice.post(f"/api/oauth/connections/{client_id}/revoke")
    assert revoked.status_code == 200
    assert revoked.json() == {"revoked": 1}
    assert token.revoked is True
    disconnected_page = alice.get("/ui/connect")
    assert 'data-client-id="chatgpt-test-client"' not in disconnected_page.text
    assert "Not connected" in disconnected_page.text


def test_university_admin_teacher_and_student_invite_portal(tmp_path: Path) -> None:
    app, state = _build_portal_env(tmp_path)

    # Seed a University Workspace + Admin user
    uni_ws = Workspace(
        id=uuid.uuid4(),
        slug="bennett-uni",
        name="Bennett Uni",
        kind="university",
        is_active=True,
    )
    admin_user = User(
        id=uuid.uuid4(),
        email="admin@bennett.edu",
        password_hash=hash_password("adminpass123"),
        full_name="Uni Admin",
        role="admin",
        university="Bennett Uni",
        is_active=True,
    )
    state["workspaces"].append(uni_ws)
    state["users"].append(admin_user)
    state["memberships"].append(
        WorkspaceMembership(
            id=uuid.uuid4(),
            workspace_id=uni_ws.id,
            user_id=admin_user.id,
            role="admin",
            status="active",
        )
    )

    admin_c = TestClient(app)
    teacher_c = TestClient(app)
    student_c = TestClient(app)

    # 1. Admin logs in via unified /login -> creates subjects, curriculum, teacher, invite code
    assert (
        admin_c.post(
            "/login",
            data={"email": "admin@bennett.edu", "password": "adminpass123"},
            follow_redirects=False,
        ).status_code
        == 303
    )
    admin_dash = admin_c.get("/app")
    assert "Members &amp; Teachers" in admin_dash.text
    assert "Student Invite Codes" in admin_dash.text

    assert admin_c.post("/api/subjects", json={"code": "NLP501", "name": "NLP"}).status_code == 201
    assert (
        admin_c.post("/api/subjects", json={"code": "SYS502", "name": "Systems"}).status_code
        == 201
    )
    assert (
        admin_c.post(
            "/api/curriculum",
            json={
                "university": "Bennett Uni",
                "program": "BTech CSE",
                "semester": 5,
                "subject_code": "NLP501",
                "is_elective": False,
            },
        ).status_code
        == 201
    )

    # Admin creates approved teacher & assigns only NLP501
    assert (
        admin_c.post(
            f"/api/workspaces/{uni_ws.id}/members",
            json={
                "email": "prof@bennett.edu",
                "full_name": "Prof NLP",
                "password": "teacherpass123",
                "role": "teacher",
            },
        ).status_code
        == 201
    )
    assert (
        admin_c.post(
            f"/api/workspaces/{uni_ws.id}/instructors",
            json={"subject_code": "NLP501", "email": "prof@bennett.edu"},
        ).status_code
        == 201
    )

    # Admin generates student invite code for Sem 5
    inv_resp = admin_c.post(
        f"/api/workspaces/{uni_ws.id}/invites",
        json={"program": "BTech CSE", "semester": 5},
    )
    assert inv_resp.status_code == 201
    invite_code = inv_resp.json()["code"]

    # 2. Teacher logs in -> manages only NLP501; blocked from SYS502 & curriculum/invites
    assert (
        teacher_c.post(
            "/login",
            data={"email": "prof@bennett.edu", "password": "teacherpass123"},
            follow_redirects=False,
        ).status_code
        == 303
    )
    assert [s["code"] for s in teacher_c.get("/api/subjects").json()] == ["NLP501"]
    assert (
        teacher_c.post(
            "/api/documents/upload",
            data={"subject_code": "SYS502", "embed": "false"},
            files={"file": ("sys.pdf", _pdf_bytes("Systems"), "application/pdf")},
        ).status_code
        == 403
    )
    assert (
        teacher_c.post(
            "/api/curriculum",
            json={
                "university": "Bennett Uni",
                "program": "BTech CSE",
                "semester": 5,
                "subject_code": "NLP501",
            },
        ).status_code
        == 403
    )

    pub_up = teacher_c.post(
        "/api/documents/upload",
        data={"subject_code": "NLP501", "is_published": "true", "embed": "false"},
        files={"file": ("nlp_pub.pdf", _pdf_bytes("Published NLP"), "application/pdf")},
    )
    assert pub_up.status_code == 201
    draft_up = teacher_c.post(
        "/api/documents/upload",
        data={"subject_code": "NLP501", "is_published": "false", "embed": "false"},
        files={"file": ("nlp_draft.pdf", _pdf_bytes("Draft NLP"), "application/pdf")},
    )
    assert draft_up.status_code == 201
    draft_doc_id = draft_up.json()["document_id"]

    # 3. Bad invite code rolls back cleanly without creating partial account
    bad_signup = student_c.post(
        "/signup",
        data={
            "full_name": "Bad Invite",
            "email": "bad@bennett.edu",
            "password": "password123",
            "invite_code": "WRONG-CODE",
        },
    )
    assert bad_signup.status_code == 400
    assert all(u.email != "bad@bennett.edu" for u in state["users"])

    # 4. Student signs up with valid invite code -> gets Personal + University student membership
    ok_signup = student_c.post(
        "/signup",
        data={
            "full_name": "Riya Student",
            "email": "riya@bennett.edu",
            "password": "studentpass123",
            "invite_code": invite_code,
        },
        follow_redirects=False,
    )
    assert ok_signup.status_code == 303
    workspaces = student_c.get("/api/workspaces").json()
    assert {w["kind"] for w in workspaces} == {"personal", "university"}

    # Switch to University workspace -> read-only access to published NLP501 only
    student_c.post(
        "/portal/switch-workspace",
        data={"workspace_id": str(uni_ws.id)},
        follow_redirects=False,
    )
    stu_dash = student_c.get("/app")
    assert stu_dash.status_code == 200
    assert "Student View" in stu_dash.text
    assert "nlp_pub" in stu_dash.text
    assert "nlp_draft" not in stu_dash.text
    pub_id = pub_up.json()["document_id"]
    assert [d["id"] for d in student_c.get("/api/documents").json()] == [pub_id]
    assert student_c.get(f"/api/documents/{draft_doc_id}").status_code == 403
    assert student_c.post("/api/subjects", json={"code": "HACK", "name": "H"}).status_code == 403
    assert student_c.get(f"/ui/documents/{draft_doc_id}", follow_redirects=False).status_code == 403
