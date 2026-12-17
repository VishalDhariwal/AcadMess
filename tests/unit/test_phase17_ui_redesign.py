"""Verification tests for the Phase UI-1..4 SaaS UI redesign and separate-route access rules."""

import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from acadmess.auth.passwords import hash_password
from acadmess.db.models import (
    Enrollment,
    SemesterCourse,
    Subject,
    SubjectInstructor,
    User,
    Workspace,
    WorkspaceMembership,
)
from tests.unit.test_phase16_security_and_storage import (
    _build_phase16_env,
    _pdf_bytes,
    _poll_job,
)


def test_personal_saas_ui_routes_quota_and_draft_default(tmp_path: Path) -> None:
    app, _container, state = _build_phase16_env(tmp_path)
    alice_c = TestClient(app)
    bob_c = TestClient(app)

    alice_c.post(
        "/signup",
        data={
            "full_name": "Alice Learner",
            "email": "alice@example.com",
            "password": "password123",
        },
        follow_redirects=False,
    )
    bob_c.post(
        "/signup",
        data={
            "full_name": "Bob Learner",
            "email": "bob@example.com",
            "password": "password123",
        },
        follow_redirects=False,
    )

    subj_resp = alice_c.post("/api/subjects", json={"code": "CSET334", "name": "Application Of AI"})
    assert subj_resp.status_code == 201
    subj_id = subj_resp.json()["id"]

    up_resp = alice_c.post(
        "/api/documents/upload",
        data={"subject_code": "CSET334", "is_published": "true", "embed": "false"},
        files={"file": ("CSET334_Lecture01.pdf", _pdf_bytes("AI lecture"), "application/pdf")},
    )
    assert up_resp.status_code == 201

    dash = alice_c.get("/app")
    assert dash.status_code == 200
    assert "Welcome back, Alice" in dash.text
    assert "CSET334 &mdash; Application Of AI" in dash.text
    assert f'/ui/subjects/{subj_id}"' in dash.text
    assert "Upload Material" in dash.text
    assert "of 100 MB used" in dash.text
    assert 'id="upload-dropzone"' in dash.text
    assert 'id="modal-upload-publish" name="is_published" value="true" />' in dash.text
    assert "Semester Curriculum" not in dash.text

    routes = (
        "/ui/subjects",
        f"/ui/subjects/{subj_id}",
        "/ui/materials",
        "/ui/connect",
        "/ui/settings",
    )
    for route in routes:
        r = alice_c.get(route)
        assert r.status_code == 200, route

    subj_page = alice_c.get(f"/ui/subjects/{subj_id}")
    assert "CSET334 &mdash; Application Of AI" in subj_page.text
    assert "CSET334_Lecture01" in subj_page.text
    assert "Course Units (0)" in subj_page.text

    # Personal owners cannot access University-only UI routes, and Bob cannot view Alice's subject
    for blocked in ("/ui/curriculum", "/ui/members", "/ui/invites"):
        assert alice_c.get(blocked).status_code == 403
    assert bob_c.get(f"/ui/subjects/{subj_id}").status_code == 403


def test_university_ui_routes_enforce_admin_teacher_student_roles(tmp_path: Path) -> None:
    app, _container, state = _build_phase16_env(tmp_path)
    uni_ws = Workspace(
        id=uuid.uuid4(),
        slug="bennett",
        name="Bennett Uni",
        kind="university",
        max_storage_bytes=10 * 1024 * 1024 * 1024,
        max_documents=500,
        max_pages=10000,
        is_active=True,
    )
    admin = User(
        id=uuid.uuid4(),
        email="admin@bennett.edu",
        password_hash=hash_password("pass12345"),
        full_name="Admin User",
        role="admin",
        is_active=True,
    )
    teacher = User(
        id=uuid.uuid4(),
        email="teacher@bennett.edu",
        password_hash=hash_password("pass12345"),
        full_name="Prof NLP",
        role="teacher",
        is_active=True,
    )
    student = User(
        id=uuid.uuid4(),
        email="student@bennett.edu",
        password_hash=hash_password("pass12345"),
        full_name="Riya Student",
        role="student",
        is_active=True,
    )
    subj_nlp = Subject(
        id=uuid.uuid4(),
        workspace_id=uni_ws.id,
        university="Bennett Uni",
        code="NLP501",
        name="NLP",
        aliases=[],
        syllabus_json={},
    )
    subj_sys = Subject(
        id=uuid.uuid4(),
        workspace_id=uni_ws.id,
        university="Bennett Uni",
        code="SYS502",
        name="Systems",
        aliases=[],
        syllabus_json={},
    )
    state["workspaces"].append(uni_ws)
    state["users"].extend([admin, teacher, student])
    state["memberships"].extend(
        [
            WorkspaceMembership(
                id=uuid.uuid4(),
                workspace_id=uni_ws.id,
                user_id=admin.id,
                role="admin",
                status="active",
            ),
            WorkspaceMembership(
                id=uuid.uuid4(),
                workspace_id=uni_ws.id,
                user_id=teacher.id,
                role="teacher",
                status="active",
            ),
            WorkspaceMembership(
                id=uuid.uuid4(),
                workspace_id=uni_ws.id,
                user_id=student.id,
                role="student",
                program="CSE",
                current_semester=5,
                status="active",
            ),
        ]
    )
    state["subjects"].extend([subj_nlp, subj_sys])
    state["instructors"].append(
        SubjectInstructor(id=uuid.uuid4(), subject_id=subj_nlp.id, user_id=teacher.id)
    )
    state["offerings"].append(
        SemesterCourse(
            id=uuid.uuid4(),
            workspace_id=uni_ws.id,
            university="Bennett Uni",
            program="CSE",
            semester=5,
            subject_id=subj_nlp.id,
            is_elective=False,
        )
    )
    state["enrollments"].append(
        Enrollment(id=uuid.uuid4(), user_id=student.id, subject_id=subj_nlp.id, status="active")
    )

    c_adm, c_tch, c_stu = TestClient(app), TestClient(app), TestClient(app)
    c_adm.post("/login", data={"email": "admin@bennett.edu", "password": "pass12345"})
    c_tch.post("/login", data={"email": "teacher@bennett.edu", "password": "pass12345"})
    c_stu.post("/login", data={"email": "student@bennett.edu", "password": "pass12345"})

    # Admin accesses all university management routes
    assert c_adm.get("/ui/curriculum").status_code == 200
    assert c_adm.get("/ui/members").status_code == 200
    assert c_adm.get("/ui/invites").status_code == 200

    # Teacher uploads published + draft doc for NLP501; blocked from SYS502, members, invites
    pub_doc = c_tch.post(
        "/api/documents/upload",
        data={"subject_code": "NLP501", "is_published": "true", "embed": "false"},
        files={"file": ("nlp_live.pdf", _pdf_bytes("Live"), "application/pdf")},
    ).json()["document_id"]
    c_tch.post(
        "/api/documents/upload",
        data={"subject_code": "NLP501", "is_published": "false", "embed": "false"},
        files={"file": ("nlp_staged.pdf", _pdf_bytes("Draft"), "application/pdf")},
    )
    assert c_tch.get(f"/ui/subjects/{subj_nlp.id}").status_code == 200
    assert c_tch.get(f"/ui/subjects/{subj_sys.id}").status_code == 403
    assert c_tch.get("/ui/curriculum").status_code == 200
    assert c_tch.get("/ui/members").status_code == 403
    assert c_tch.get("/ui/invites").status_code == 403

    # Student sees enrolled NLP501 subject page read-only with live docs only
    stu_subj = c_stu.get(f"/ui/subjects/{subj_nlp.id}")
    assert stu_subj.status_code == 200
    assert "nlp_live" in stu_subj.text
    assert "nlp_staged" not in stu_subj.text
    assert "Upload to NLP501" not in stu_subj.text
    assert c_stu.get(f"/ui/subjects/{subj_sys.id}").status_code == 403
    assert c_stu.get(f"/ui/documents/{pub_doc}").status_code == 403
    assert c_stu.get("/ui/members").status_code == 403
    assert c_stu.get("/ui/invites").status_code == 403


def test_apostrophe_onclick_safety_and_multi_file_async_queue(tmp_path: Path) -> None:
    app, container, _state = _build_phase16_env(tmp_path)
    try:
        client = TestClient(app)
        signup = client.post(
            "/signup",
            data={
                "full_name": "Vishal Dhariwal",
                "email": "vishal@example.com",
                "password": "password123",
            },
            follow_redirects=False,
        )
        assert signup.status_code == 303

        subj_resp = client.post(
            "/api/subjects",
            json={"code": "3045", "name": "Competitive Programming"},
        )
        assert subj_resp.status_code == 201
        subj_id = subj_resp.json()["id"]

        # Enqueue two documents back-to-back in background mode, including apostrophe title
        up1 = client.post(
            "/api/documents/upload",
            data={
                "subject_code": "3045",
                "doc_type": "slides",
                "doc_order": "1",
                "async_mode": "true",
            },
            files={"file": ("Newton's Law.pdf", _pdf_bytes("Newton laws"), "application/pdf")},
        )
        up2 = client.post(
            "/api/documents/upload",
            data={
                "subject_code": "3045",
                "doc_type": "notes",
                "doc_order": "2",
                "async_mode": "true",
            },
            files={"file": ("Euler's Method.pdf", _pdf_bytes("Euler steps"), "application/pdf")},
        )
        assert up1.status_code == 202
        assert up2.status_code == 202
        j1 = _poll_job(client, up1.json()["job_id"])
        j2 = _poll_job(client, up2.json()["job_id"])
        assert j1["status"] == "completed"
        assert j2["status"] == "completed"

        subj_html = client.get(f"/ui/subjects/{subj_id}").text
        assert 'id="modal-upload-file" type="file" name="file"' in subj_html
        assert "multiple required" in subj_html
        assert 'id="modal-upload-queue"' in subj_html
        assert "openUploadModalFromEl(this)" in subj_html
        assert "deleteDocFromEl(this)" in subj_html
        assert "openUploadModal('3045'" not in subj_html
        assert "deleteDoc('" not in subj_html
        assert 'data-university="Vishal Dhariwal&#x27;s Workspace"' in subj_html
        assert 'data-doc-title="Newton&#x27;s Law"' in subj_html

        mats_html = client.get("/ui/materials").text
        assert "openUploadModalFromEl(this)" in mats_html
        assert "deleteDocFromEl(this)" in mats_html
        assert "openUploadModal('3045'" not in mats_html
        assert "deleteDoc('" not in mats_html
    finally:
        if container.ingestion_worker is not None:
            container.ingestion_worker.shutdown(wait=True)
