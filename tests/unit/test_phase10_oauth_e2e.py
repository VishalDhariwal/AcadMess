"""End-to-end OAuth 2.1, DCR, PKCE, and per-token isolation tests (Phase 10)."""

import base64
import hashlib
import json
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer
from acadmess.auth import hash_token
from acadmess.config import Settings
from acadmess.db.models import (
    Enrollment,
    OAuthClient,
    OAuthCode,
    SemesterCourse,
    Subject,
    User,
)
from acadmess.db.models import OAuthToken as OAuthTokenRow
from acadmess.providers.rerankers import NoOpRerankerProvider
from acadmess.retrieval.search import RetrievalService
from acadmess.storage.local import LocalFilesystemStorage


def _pkce_pair() -> tuple[str, str]:
    verifier = "test-pkce-verifier-string-0123456789abcdef"
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def _build_oauth_test_env(tmp_path: Path, *, allow_self_scope: bool = True):
    storage = LocalFilesystemStorage(tmp_path / "storage")
    sem5_core_id = uuid.uuid4()
    sem5_elec_a_id = uuid.uuid4()
    sem5_elec_b_id = uuid.uuid4()
    sem1_id = uuid.uuid4()

    subj_core = Subject(
        id=sem5_core_id, university="UniA", code="CS501", name="NLP", aliases=[], syllabus_json={}
    )
    subj_elec_a = Subject(
        id=sem5_elec_a_id,
        university="UniA",
        code="CSET245",
        name="Segmentation",
        aliases=[],
        syllabus_json={},
    )
    subj_elec_b = Subject(
        id=sem5_elec_b_id,
        university="UniA",
        code="CS599",
        name="Compilers",
        aliases=[],
        syllabus_json={},
    )
    subj_sem1 = Subject(
        id=sem1_id,
        university="UniA",
        code="CS101",
        name="Intro C",
        aliases=[],
        syllabus_json={},
    )

    offerings = [
        SemesterCourse(
            id=uuid.uuid4(),
            university="UniA",
            program="CSE",
            semester=5,
            subject_id=sem5_core_id,
            is_elective=False,
            subject=subj_core,
        ),
        SemesterCourse(
            id=uuid.uuid4(),
            university="UniA",
            program="CSE",
            semester=5,
            subject_id=sem5_elec_a_id,
            is_elective=True,
            subject=subj_elec_a,
        ),
        SemesterCourse(
            id=uuid.uuid4(),
            university="UniA",
            program="CSE",
            semester=5,
            subject_id=sem5_elec_b_id,
            is_elective=True,
            subject=subj_elec_b,
        ),
        SemesterCourse(
            id=uuid.uuid4(),
            university="UniA",
            program="CSE",
            semester=1,
            subject_id=sem1_id,
            is_elective=False,
            subject=subj_sem1,
        ),
    ]

    subjects_by_id = {
        sem5_core_id: subj_core,
        sem5_elec_a_id: subj_elec_a,
        sem5_elec_b_id: subj_elec_b,
        sem1_id: subj_sem1,
    }
    store = {
        "users": [],
        "enrollments": [],
        "clients": {},
        "codes": {},
        "tokens": [],
    }

    class _FakeExec:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

    class _FakeSess:
        def scalar(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            if "FROM oauth_clients" in sql:
                cid = next(iter(params.values()), None)
                return store["clients"].get(cid)
            if "FROM oauth_codes" in sql:
                code_val = next(iter(params.values()), None)
                row = store["codes"].get(code_val)
                if row is None:
                    return None
                if "used IS false" in sql and row.used:
                    return None
                return row
            if "FROM oauth_tokens" in sql:
                h = next(iter(params.values()), None)
                for tok in store["tokens"]:
                    if (tok.token_hash == h or tok.refresh_token_hash == h) and (
                        "revoked IS false" not in sql or not tok.revoked
                    ):
                        return tok
                return None
            if "FROM users" in sql:
                for val in params.values():
                    for u in store["users"]:
                        if u.id == val or u.email == val:
                            return u
                return None
            return None

        def scalars(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            if "FROM semester_courses" in sql:
                uni = params.get("university_1")
                prog = params.get("program_1")
                sem = params.get("semester_1")
                out = [
                    o
                    for o in offerings
                    if (not uni or o.university == uni)
                    and (not prog or o.program == prog)
                    and (not sem or o.semester == sem)
                ]
                return _FakeExec(out)
            if "FROM enrollments" in sql:
                uid = next((v for v in params.values() if isinstance(v, uuid.UUID)), None)
                return _FakeExec([e for e in store["enrollments"] if e.user_id == uid])
            if "FROM subjects" in sql:
                in_sets = [
                    set(v) if isinstance(v, list | tuple | set | frozenset) else {v}
                    for k, v in params.items()
                    if "id" in k
                ]
                out = [
                    s
                    for sid, s in subjects_by_id.items()
                    if not in_sets or any(sid in st for st in in_sets)
                ]
                return _FakeExec(out)
            if "FROM oauth_tokens" in sql:
                h = next(iter(params.values()), None)
                return _FakeExec(
                    [t for t in store["tokens"] if t.token_hash == h or t.refresh_token_hash == h]
                )
            return _FakeExec([])

        def execute(self, stmt):
            sql = str(stmt)
            if "FROM enrollments" in sql:
                uid = next(
                    (v for v in stmt.compile().params.values() if isinstance(v, uuid.UUID)),
                    None,
                )
                return _FakeExec(
                    [
                        (e, subjects_by_id[e.subject_id])
                        for e in store["enrollments"]
                        if e.user_id == uid and e.status == "active"
                    ]
                )
            if "FROM documents" in sql:
                return _FakeExec([(sem5_core_id, 1), (sem5_elec_a_id, 1)])
            if "FROM course_units" in sql:
                return _FakeExec([])
            return _FakeExec([])

        def add(self, obj):
            if getattr(obj, "id", None) is None and hasattr(obj, "id"):
                obj.id = uuid.uuid4()
            if isinstance(obj, User):
                store["users"].append(obj)
            elif isinstance(obj, Enrollment):
                store["enrollments"].append(obj)
            elif isinstance(obj, OAuthClient):
                store["clients"][obj.client_id] = obj
            elif isinstance(obj, OAuthCode):
                store["codes"][obj.code] = obj
            elif isinstance(obj, OAuthTokenRow):
                store["tokens"].append(obj)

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
        env_mode="dev",
        org_mode=True,
        allow_self_scope=allow_self_scope,
        session_secret="oauth-test-secret-0123456789abcdef",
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
    app = create_app(container=container, mount_mcp=True)
    return (
        TestClient(app, base_url="http://localhost:8080"),
        store,
        sem5_core_id,
        sem5_elec_a_id,
        sem5_elec_b_id,
        sem1_id,
    )


def _parse_mcp_sse_or_json(resp) -> dict:
    ctype = resp.headers.get("content-type", "")
    if "application/json" in ctype:
        return resp.json()
    for line in resp.text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])
    raise AssertionError(f"Unexpected MCP response: {resp.text}")


def test_oauth_discovery_dcr_pkce_login_and_scoped_mcp_calls(tmp_path: Path) -> None:
    client, store, core_id, elec_a_id, elec_b_id, sem1_id = _build_oauth_test_env(tmp_path)
    verifier, challenge = _pkce_pair()

    with client:
        # 1. Discovery metadata at root
        prm = client.get("/.well-known/oauth-protected-resource/mcp")
        assert prm.status_code == 200
        assert prm.json()["authorization_servers"] == ["http://localhost:8080/"]

        as_meta = client.get("/.well-known/oauth-authorization-server")
        assert as_meta.status_code == 200
        meta_json = as_meta.json()
        assert meta_json["registration_endpoint"].endswith("/register")
        assert meta_json["token_endpoint"].endswith("/token")

        # 2. Unauthenticated /mcp returns 401 with resource_metadata header
        unauth = client.post("/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert unauth.status_code == 401
        assert "resource_metadata=" in unauth.headers["www-authenticate"]

        # 3. Dynamic Client Registration (public PKCE client)
        reg = client.post(
            "/register",
            json={
                "client_name": "ChatGPT",
                "redirect_uris": ["https://chatgpt.com/connector/oauth/cb"],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            },
        )
        assert reg.status_code == 201
        client_id = reg.json()["client_id"]

        # 4. /authorize redirects to /oauth/login?tx=...
        auth_resp = client.get(
            "/authorize",
            params={
                "client_id": client_id,
                "redirect_uri": "https://chatgpt.com/connector/oauth/cb",
                "response_type": "code",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "xyz123",
            },
            follow_redirects=False,
        )
        assert auth_resp.status_code == 302
        login_url = auth_resp.headers["location"]
        assert login_url.startswith("/oauth/login?tx=")
        tx_token = parse_qs(urlparse(login_url).query)["tx"][0]

        # 5. Student loads login UI and signs up as Semester 5 selecting elective A only
        login_form = client.get(login_url)
        assert login_form.status_code == 200
        assert "Testing Mode: Select Your Academic Scope" in login_form.text

        submit = client.post(
            "/oauth/login",
            data={
                "tx": tx_token,
                "email": "vishal.sem5@uni.edu",
                "password": "password123",
                "full_name": "Vishal Sem 5",
                "university": "UniA",
                "program": "CSE",
                "semester": "5",
                "elective_ids": [str(elec_a_id)],
            },
            follow_redirects=False,
        )
        assert submit.status_code == 303
        cb_url = submit.headers["location"]
        cb_qs = parse_qs(urlparse(cb_url).query)
        assert cb_qs["state"] == ["xyz123"]
        code = cb_qs["code"][0]

        # 6. Exchange PKCE code for OAuth access + refresh tokens
        tok_resp = client.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": "https://chatgpt.com/connector/oauth/cb",
                "client_id": client_id,
                "code_verifier": verifier,
            },
        )
        assert tok_resp.status_code == 200
        access_token = tok_resp.json()["access_token"]
        refresh_token = tok_resp.json()["refresh_token"]

        # Single-use auth code cannot be replayed
        replay = client.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": "https://chatgpt.com/connector/oauth/cb",
                "client_id": client_id,
                "code_verifier": verifier,
            },
        )
        assert replay.status_code == 400

        # 7. Call MCP initialize + list_subjects with Bearer OAuth token
        mcp_headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        init_resp = client.post(
            "/mcp/",
            headers=mcp_headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "chatgpt-test", "version": "1.0"},
                },
            },
        )
        assert init_resp.status_code == 200
        session_id = init_resp.headers.get("mcp-session-id")
        if session_id:
            mcp_headers["mcp-session-id"] = session_id

        client.post(
            "/mcp/",
            headers=mcp_headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )

        tools_call = client.post(
            "/mcp/",
            headers=mcp_headers,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "list_subjects", "arguments": {}},
            },
        )
        assert tools_call.status_code == 200
        rpc_data = _parse_mcp_sse_or_json(tools_call)
        returned_subjects = rpc_data["result"]["structuredContent"]["subjects"]
        returned_ids = {uuid.UUID(s["subject_id"]) for s in returned_subjects}
        # Sem 5 core + elected elective A only — NO Sem 1, NO non-elected elective B
        assert returned_ids == {core_id, elec_a_id}
        assert sem1_id not in returned_ids
        assert elec_b_id not in returned_ids

        # 8. Revoking token immediately blocks further /mcp/ calls with 401
        rev = client.post(
            "/revoke",
            data={"token": access_token, "client_id": client_id, "client_secret": ""},
        )
        assert rev.status_code == 200
        after_revoke = client.post(
            "/mcp/",
            headers=mcp_headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "list_subjects", "arguments": {}},
            },
        )
        assert after_revoke.status_code == 401

        # 9. Expired token is also rejected with 401
        expired_raw = "expired-token-sample"
        store["tokens"].append(
            OAuthTokenRow(
                token_hash=hash_token(expired_raw),
                refresh_token_hash=hash_token("expired-refresh"),
                client_id=client_id,
                user_id=store["users"][0].id,
                scopes_json=[],
                expires_at=datetime.now(UTC) - timedelta(minutes=5),
                revoked=False,
            )
        )
        expired_resp = client.post(
            "/mcp/",
            headers={**mcp_headers, "Authorization": f"Bearer {expired_raw}"},
            json={"jsonrpc": "2.0", "id": 4, "method": "initialize"},
        )
        assert expired_resp.status_code == 401
        assert refresh_token != access_token


def test_verified_mode_disables_self_signup_on_oauth_login(tmp_path: Path) -> None:
    client, _store, *_ = _build_oauth_test_env(tmp_path, allow_self_scope=False)
    _verifier, challenge = _pkce_pair()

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
        login_url = auth_resp.headers["location"]
        tx_token = parse_qs(urlparse(login_url).query)["tx"][0]

        form_resp = client.get(login_url)
        assert "Testing Mode" not in form_resp.text

        # Unknown student cannot self-register when allow_self_scope=False
        denied = client.post(
            "/oauth/login",
            data={
                "tx": tx_token,
                "email": "stranger@uni.edu",
                "password": "password123",
            },
        )
        assert denied.status_code == 401
