"""Unit and E2E tests for Phase 13 workspace authorization and OAuth multi-workspace consent."""

import base64
import hashlib
import json
import re
import uuid
from contextlib import contextmanager
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer
from acadmess.auth.passwords import hash_password
from acadmess.auth.policy import AccessPolicy
from acadmess.config import Settings
from acadmess.db.models import (
    Enrollment,
    OAuthClient,
    OAuthCode,
    SemesterCourse,
    Subject,
    SubjectInstructor,
    User,
    Workspace,
    WorkspaceMembership,
)
from acadmess.db.models import OAuthToken as OAuthTokenRow
from acadmess.providers.rerankers import NoOpRerankerProvider
from acadmess.retrieval.search import RetrievalService
from acadmess.storage.local import LocalFilesystemStorage


def _pkce_pair() -> tuple[str, str]:
    verifier = "phase13-verifier-0123456789abcdefghijklmnopqrstuvwxyz"
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    return verifier, challenge


def _parse_mcp(resp) -> dict:
    ctype = resp.headers.get("content-type", "")
    if "text/event-stream" in ctype:
        for line in resp.text.splitlines():
            if line.startswith("data:"):
                payload = line.removeprefix("data:").strip()
                if payload:
                    return json.loads(payload)
    return resp.json()


def _build_multi_workspace_env(tmp_path):
    storage = LocalFilesystemStorage(tmp_path / "storage")

    alice = User(
        id=uuid.uuid4(),
        email="alice@uni.edu",
        password_hash=hash_password("pass12345"),
        full_name="Alice",
        role="student",
        is_active=True,
    )
    bob = User(
        id=uuid.uuid4(),
        email="bob@uni.edu",
        password_hash=hash_password("pass12345"),
        full_name="Bob",
        role="student",
        is_active=True,
    )
    teacher_u1 = User(
        id=uuid.uuid4(),
        email="prof@uniA.edu",
        password_hash=hash_password("pass12345"),
        full_name="Prof A",
        role="teacher",
        is_active=True,
    )
    admin_u1 = User(
        id=uuid.uuid4(),
        email="admin@uniA.edu",
        password_hash=hash_password("pass12345"),
        full_name="Admin A",
        role="admin",
        is_active=True,
    )

    ws_personal_a = Workspace(
        id=uuid.uuid4(),
        slug="personal-alice",
        name="Alice's Workspace",
        kind="personal",
        owner_user_id=alice.id,
        is_active=True,
    )
    ws_personal_b = Workspace(
        id=uuid.uuid4(),
        slug="personal-bob",
        name="Bob's Workspace",
        kind="personal",
        owner_user_id=bob.id,
        is_active=True,
    )
    ws_uni_a = Workspace(
        id=uuid.uuid4(),
        slug="uni-a",
        name="UniA",
        kind="university",
        is_active=True,
    )
    ws_uni_b = Workspace(
        id=uuid.uuid4(),
        slug="uni-b",
        name="UniB",
        kind="university",
        is_active=True,
    )

    subj_pa = Subject(
        id=uuid.uuid4(),
        workspace_id=ws_personal_a.id,
        university="Alice's Workspace",
        code="PERS101",
        name="Alice Notes",
        aliases=[],
        syllabus_json={},
    )
    subj_pb = Subject(
        id=uuid.uuid4(),
        workspace_id=ws_personal_b.id,
        university="Bob's Workspace",
        code="PERS101",
        name="Bob Notes",
        aliases=[],
        syllabus_json={},
    )
    subj_ua_taught = Subject(
        id=uuid.uuid4(),
        workspace_id=ws_uni_a.id,
        university="UniA",
        code="CS501",
        name="NLP",
        aliases=[],
        syllabus_json={},
    )
    subj_ua_other = Subject(
        id=uuid.uuid4(),
        workspace_id=ws_uni_a.id,
        university="UniA",
        code="CS502",
        name="Systems",
        aliases=[],
        syllabus_json={},
    )
    subj_ub = Subject(
        id=uuid.uuid4(),
        workspace_id=ws_uni_b.id,
        university="UniB",
        code="BIO101",
        name="Biology",
        aliases=[],
        syllabus_json={},
    )

    memberships = [
        WorkspaceMembership(
            id=uuid.uuid4(),
            workspace_id=ws_personal_a.id,
            user_id=alice.id,
            role="owner",
            status="active",
        ),
        WorkspaceMembership(
            id=uuid.uuid4(),
            workspace_id=ws_uni_a.id,
            user_id=alice.id,
            role="student",
            program="CSE",
            current_semester=5,
            status="active",
        ),
        WorkspaceMembership(
            id=uuid.uuid4(),
            workspace_id=ws_personal_b.id,
            user_id=bob.id,
            role="owner",
            status="active",
        ),
        WorkspaceMembership(
            id=uuid.uuid4(),
            workspace_id=ws_uni_a.id,
            user_id=teacher_u1.id,
            role="teacher",
            status="active",
        ),
        WorkspaceMembership(
            id=uuid.uuid4(),
            workspace_id=ws_uni_a.id,
            user_id=admin_u1.id,
            role="admin",
            status="active",
        ),
    ]
    offerings = [
        SemesterCourse(
            id=uuid.uuid4(),
            workspace_id=ws_uni_a.id,
            university="UniA",
            program="CSE",
            semester=5,
            subject_id=subj_ua_taught.id,
            is_elective=False,
        ),
        SemesterCourse(
            id=uuid.uuid4(),
            workspace_id=ws_uni_a.id,
            university="UniA",
            program="CSE",
            semester=1,
            subject_id=subj_ua_other.id,
            is_elective=False,
        ),
    ]
    enrollments = [
        Enrollment(
            id=uuid.uuid4(),
            user_id=alice.id,
            subject_id=subj_ua_taught.id,
            status="active",
        ),
        # Even if stale Sem 1 enrollment exists, Sem 5 student cannot see CS502
        Enrollment(
            id=uuid.uuid4(),
            user_id=alice.id,
            subject_id=subj_ua_other.id,
            status="active",
        ),
    ]
    instructors = [
        SubjectInstructor(
            id=uuid.uuid4(),
            subject_id=subj_ua_taught.id,
            user_id=teacher_u1.id,
        )
    ]

    users_by_id = {u.id: u for u in (alice, bob, teacher_u1, admin_u1)}
    users_by_email = {u.email: u for u in (alice, bob, teacher_u1, admin_u1)}
    workspaces = {
        w.id: w for w in (ws_personal_a, ws_personal_b, ws_uni_a, ws_uni_b)
    }
    subjects = [subj_pa, subj_pb, subj_ua_taught, subj_ua_other, subj_ub]
    oauth_clients: dict[str, OAuthClient] = {}
    oauth_codes: dict[str, OAuthCode] = {}
    oauth_tokens: list[OAuthTokenRow] = []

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

    class _FakeSess:
        def scalar(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            vals = list(params.values())
            if "FROM users" in sql:
                for v in vals:
                    if v in users_by_id:
                        return users_by_id[v]
                    if v in users_by_email:
                        return users_by_email[v]
                return None
            if "FROM oauth_clients" in sql:
                return oauth_clients.get(vals[0]) if vals else None
            if "FROM oauth_codes" in sql:
                row = oauth_codes.get(vals[0]) if vals else None
                if row and ("used IS false" not in sql or not row.used):
                    return row
                return None
            if "FROM oauth_tokens" in sql:
                h = vals[0] if vals else None
                for t in oauth_tokens:
                    if (t.token_hash == h or t.refresh_token_hash == h) and (
                        "revoked IS false" not in sql or not t.revoked
                    ):
                        return t
                return None
            return None

        @staticmethod
        def _flat_vals(params):
            out = set()
            for v in params.values():
                if isinstance(v, (list, tuple, set)):
                    out.update(v)
                else:
                    out.add(v)
            return out

        def scalars(self, stmt):
            sql = str(stmt)
            vals = self._flat_vals(stmt.compile().params)
            if "FROM subjects" in sql:
                if "JOIN subject_instructors" in sql:
                    ws_ids = {v for v in vals if v in workspaces}
                    uids = {v for v in vals if v in users_by_id}
                    taught_sids = {
                        ins.subject_id for ins in instructors if ins.user_id in uids
                    }
                    return _FakeScalars(
                        [
                            s.id
                            for s in subjects
                            if s.workspace_id in ws_ids and s.id in taught_sids
                        ]
                    )
                if "subjects.code" not in sql:
                    ws_ids = {v for v in vals if v in workspaces}
                    return _FakeScalars([s.id for s in subjects if s.workspace_id in ws_ids])
                allowed_ids = {v for v in vals if isinstance(v, uuid.UUID)}
                return _FakeScalars([s for s in subjects if s.id in allowed_ids])
            if "FROM semester_courses" in sql:
                return _FakeScalars(offerings)
            return _FakeScalars([])

        def execute(self, stmt):
            sql = str(stmt)
            vals = self._flat_vals(stmt.compile().params)
            if "FROM workspaces" in sql and "workspace_memberships" in sql:
                uid = next((v for v in vals if v in users_by_id), None)
                rows = [
                    (workspaces[m.workspace_id], m)
                    for m in memberships
                    if m.user_id == uid and m.status == "active"
                ]
                return _FakeExec(rows)
            if "FROM workspace_memberships" in sql:
                uid = next((v for v in vals if v in users_by_id), None)
                rows = [
                    (m, workspaces[m.workspace_id])
                    for m in memberships
                    if m.user_id == uid and m.status == "active"
                ]
                return _FakeExec(rows)
            if "FROM enrollments JOIN subjects" in sql:
                uid = next((v for v in vals if v in users_by_id), None)
                subj_map = {s.id: s for s in subjects}
                return _FakeExec(
                    [
                        (e, subj_map[e.subject_id])
                        for e in enrollments
                        if e.user_id == uid and e.status == "active"
                    ]
                )
            if "FROM documents" in sql:
                return _FakeExec([])
            if "FROM course_units" in sql:
                return _FakeExec([])
            return _FakeExec([])

        def add(self, obj):
            if isinstance(obj, OAuthClient):
                oauth_clients[obj.client_id] = obj
            elif isinstance(obj, OAuthCode):
                oauth_codes[obj.code] = obj
            elif isinstance(obj, OAuthTokenRow):
                oauth_tokens.append(obj)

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
        allow_self_scope=False,
        session_secret="phase13-secret-0123456789abcdef01",
        public_base_url="http://localhost:8080",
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
    client = TestClient(create_app(container=container, mount_mcp=True))
    return (
        client,
        _FakeSess(),
        {
            "alice": alice,
            "bob": bob,
            "teacher_u1": teacher_u1,
            "admin_u1": admin_u1,
            "ws_personal_a": ws_personal_a,
            "ws_personal_b": ws_personal_b,
            "ws_uni_a": ws_uni_a,
            "ws_uni_b": ws_uni_b,
            "subj_pa": subj_pa,
            "subj_pb": subj_pb,
            "subj_ua_taught": subj_ua_taught,
            "subj_ua_other": subj_ua_other,
            "subj_ub": subj_ub,
        },
    )


def test_workspace_role_isolation_personal_teacher_admin_student(tmp_path) -> None:
    _client, sess, ids = _build_multi_workspace_env(tmp_path)

    # Bob sees ONLY his personal workspace subject (not Alice's or UniA's or UniB's)
    bob_scope = AccessPolicy.resolve_scope_for_user(sess, ids["bob"].id)
    assert bob_scope.is_admin is False
    assert bob_scope.allowed_subject_ids == frozenset({ids["subj_pb"].id})

    # UniA admin sees all UniA subjects ONLY — strictly blocked from UniB and Personal A/B
    admin_scope = AccessPolicy.resolve_scope_for_user(sess, ids["admin_u1"].id)
    assert admin_scope.is_admin is False
    assert admin_scope.allowed_subject_ids == frozenset(
        {ids["subj_ua_taught"].id, ids["subj_ua_other"].id}
    )
    assert ids["subj_ub"].id not in admin_scope.allowed_subject_ids
    assert ids["subj_pa"].id not in admin_scope.allowed_subject_ids

    # UniA teacher sees ONLY subjects assigned via SubjectInstructor
    teacher_scope = AccessPolicy.resolve_scope_for_user(sess, ids["teacher_u1"].id)
    assert teacher_scope.allowed_subject_ids == frozenset({ids["subj_ua_taught"].id})

    # Alice scoped to UniA only sees Sem 5 CS501 (not Sem 1 CS502)
    alice_uni_scope = AccessPolicy.resolve_scope_for_user(
        sess, ids["alice"].id, workspace_ids=[ids["ws_uni_a"].id]
    )
    assert alice_uni_scope.allowed_subject_ids == frozenset({ids["subj_ua_taught"].id})

    # Alice cannot query Bob's workspace even if explicitly passed
    spoof_scope = AccessPolicy.resolve_scope_for_user(
        sess, ids["alice"].id, workspace_ids=[ids["ws_personal_b"].id]
    )
    assert spoof_scope.allowed_subject_ids == frozenset()


def test_oauth_multi_workspace_consent_binds_mcp_token_and_refresh(tmp_path) -> None:
    client, _sess, ids = _build_multi_workspace_env(tmp_path)
    verifier, challenge = _pkce_pair()

    with client:
        reg = client.post(
            "/register",
            json={
                "client_name": "ChatGPT",
                "redirect_uris": ["https://chatgpt.com/cb"],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            },
        )
        assert reg.status_code == 201
        cid = reg.json()["client_id"]

        auth_resp = client.get(
            "/authorize",
            params={
                "client_id": cid,
                "redirect_uri": "https://chatgpt.com/cb",
                "response_type": "code",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
            follow_redirects=False,
        )
        tx = parse_qs(urlparse(auth_resp.headers["location"]).query)["tx"][0]

        # Step 1 login: Alice has 2 workspaces -> sees workspace consent screen
        consent_page = client.post(
            "/oauth/login",
            data={"tx": tx, "email": "alice@uni.edu", "password": "pass12345"},
            follow_redirects=False,
        )
        assert consent_page.status_code == 200
        assert "Choose Workspaces to Share" in consent_page.text
        assert (
            "Alice&#x27;s Workspace" in consent_page.text
            or "Alice's Workspace" in consent_page.text
        )
        assert "UniA" in consent_page.text

        m = re.search(r'name="consent_token" value="([^"]+)"', consent_page.text)
        assert m is not None
        consent_token = m.group(1)

        # Step 2: Alice selects ONLY her Personal Workspace (excluding UniA)
        submit = client.post(
            "/oauth/login",
            data={
                "tx": tx,
                "consent_token": consent_token,
                "workspace_ids": [str(ids["ws_personal_a"].id)],
            },
            follow_redirects=False,
        )
        assert submit.status_code == 303
        code = parse_qs(urlparse(submit.headers["location"]).query)["code"][0]

        tok = client.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": "https://chatgpt.com/cb",
                "client_id": cid,
                "code_verifier": verifier,
            },
        )
        assert tok.status_code == 200
        refresh_token = tok.json()["refresh_token"]

        # Refresh preserves the authorized workspace restriction
        ref = client.post(
            "/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": cid,
            },
        )
        assert ref.status_code == 200
        rotated_token = ref.json()["access_token"]

        headers = {
            "Authorization": f"Bearer {rotated_token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        init_resp = client.post(
            "/mcp/",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "chatgpt", "version": "1.0"},
                },
            },
        )
        assert init_resp.status_code == 200
        if sid := init_resp.headers.get("mcp-session-id"):
            headers["mcp-session-id"] = sid
        client.post(
            "/mcp/",
            headers=headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )

        res = client.post(
            "/mcp/",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "list_subjects", "arguments": {}},
            },
        )
        assert res.status_code == 200
        returned = _parse_mcp(res)["result"]["structuredContent"]["subjects"]
        returned_ids = {uuid.UUID(s["subject_id"]) for s in returned}
        assert returned_ids == {ids["subj_pa"].id}
        assert ids["subj_ua_taught"].id not in returned_ids
        assert ids["subj_pb"].id not in returned_ids
