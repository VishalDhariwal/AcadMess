"""Unit tests for Phase 12 workspace schema, memberships, invite codes, and quotas."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from acadmess.auth.passwords import hash_password
from acadmess.config import Settings
from acadmess.db import Base
from acadmess.db.models import (
    Document,
    Enrollment,
    SemesterCourse,
    Subject,
    SubjectInstructor,
    User,
    Workspace,
    WorkspaceInviteCode,
    WorkspaceMembership,
)
from acadmess.services.courses import CourseService
from acadmess.services.workspaces import QuotaExceededError, WorkspaceService


def _fake_workspace_session():
    store: dict[str, list] = {
        "workspaces": [],
        "memberships": [],
        "invites": [],
        "subjects": [],
        "offerings": [],
        "enrollments": [],
        "documents": [],
        "instructors": [],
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
        def scalar(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            if "FROM workspaces" in sql:
                for ws in store["workspaces"]:
                    if (
                        (ws.id in params.values())
                        or (ws.slug in params.values())
                        or ("owner_user_id" in sql and ws.owner_user_id in params.values())
                    ):
                        return ws
                return None
            if "FROM workspace_memberships" in sql:
                vals = set(params.values())
                for m in store["memberships"]:
                    if m.workspace_id in vals and m.user_id in vals:
                        return m
                return None
            if "FROM workspace_invite_codes" in sql:
                vals = set(params.values())
                for inv in store["invites"]:
                    if inv.code in vals or inv.id in vals:
                        return inv
                return None
            if "FROM subjects" in sql:
                vals = set(params.values())
                for s in store["subjects"]:
                    if s.id in vals:
                        return s
                    if s.code in vals and (s.workspace_id in vals or s.university in vals):
                        return s
                return None
            if "FROM subject_instructors" in sql:
                vals = set(params.values())
                for ins in store["instructors"]:
                    if ins.subject_id in vals and ins.user_id in vals:
                        return ins
                return None
            return None

        def scalars(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            if "FROM semester_courses" in sql:
                vals = set(params.values())
                rows = [
                    o
                    for o in store["offerings"]
                    if o.university in vals and o.program in vals and o.semester in vals
                ]
                return _FakeScalars(rows)
            if "FROM enrollments" in sql:
                vals = set(params.values())
                return _FakeScalars([e for e in store["enrollments"] if e.user_id in vals])
            return _FakeScalars([])

        def execute(self, stmt):
            sql = str(stmt)
            params = stmt.compile().params
            if "documents.file_size_bytes" in sql and "documents.total_pages" in sql:
                ws_id = next((v for v in params.values() if isinstance(v, uuid.UUID)), None)
                docs = [d for d in store["documents"] if d.workspace_id == ws_id]
                return _FakeExec(
                    [
                        (
                            sum(d.file_size_bytes for d in docs),
                            len(docs),
                            sum(d.total_pages for d in docs),
                        )
                    ]
                )
            return _FakeExec([])

        def add(self, obj):
            if getattr(obj, "id", None) is None and hasattr(obj, "id"):
                obj.id = uuid.uuid4()
            if isinstance(obj, Workspace):
                store["workspaces"].append(obj)
            elif isinstance(obj, WorkspaceMembership):
                store["memberships"].append(obj)
            elif isinstance(obj, WorkspaceInviteCode):
                store["invites"].append(obj)
            elif isinstance(obj, Subject):
                store["subjects"].append(obj)
            elif isinstance(obj, Enrollment):
                store["enrollments"].append(obj)
            elif isinstance(obj, SubjectInstructor):
                store["instructors"].append(obj)
            elif isinstance(obj, Document):
                store["documents"].append(obj)

        def flush(self):
            pass

    return _FakeSess(), store


def test_phase12_tables_registered_in_metadata() -> None:
    expected = {
        "workspaces",
        "workspace_memberships",
        "workspace_invite_codes",
        "subject_instructors",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_personal_workspace_creation_and_subject_isolation() -> None:
    sess, _store = _fake_workspace_session()
    svc = WorkspaceService()
    courses = CourseService()
    cfg = Settings()

    u1 = User(
        id=uuid.uuid4(),
        email="alice@example.com",
        password_hash=hash_password("pass12345"),
        full_name="Alice",
        role="student",
    )
    u2 = User(
        id=uuid.uuid4(),
        email="bob@example.com",
        password_hash=hash_password("pass12345"),
        full_name="Bob",
        role="student",
    )

    ws1 = svc.ensure_personal_workspace(sess, u1, settings=cfg)
    ws1_again = svc.ensure_personal_workspace(sess, u1, settings=cfg)
    ws2 = svc.ensure_personal_workspace(sess, u2, settings=cfg)

    assert ws1.id == ws1_again.id
    assert ws1.kind == "personal"
    assert ws1.max_storage_bytes == 100 * 1024 * 1024
    assert ws1.max_documents == 25
    assert ws1.max_pages == 1000
    assert ws1.id != ws2.id

    # Two different personal workspaces can each create CS101 independently
    s1 = courses.create_subject(
        sess, code="CS101", name="Alice CS", university=ws1.slug, workspace_id=ws1.id
    )
    s2 = courses.create_subject(
        sess, code="CS101", name="Bob CS", university=ws2.slug, workspace_id=ws2.id
    )
    assert s1.id != s2.id
    assert s1.workspace_id == ws1.id
    assert s2.workspace_id == ws2.id


def test_teacher_assignment_and_student_invite_code_redemption() -> None:
    sess, store = _fake_workspace_session()
    svc = WorkspaceService()
    courses = CourseService()

    uni_ws = svc.create_workspace(sess, name="Bennett University", kind="university")
    subj = courses.create_subject(
        sess,
        code="CSET245",
        name="Image Segmentation",
        university=uni_ws.name,
        workspace_id=uni_ws.id,
    )
    store["offerings"].append(
        SemesterCourse(
            id=uuid.uuid4(),
            workspace_id=uni_ws.id,
            university=uni_ws.name,
            program="BTech CSE",
            semester=5,
            subject_id=subj.id,
            is_elective=False,
        )
    )

    teacher = User(
        id=uuid.uuid4(),
        email="prof@bennett.edu",
        password_hash=hash_password("profpass1"),
        full_name="Prof Rao",
        role="student",
    )
    student = User(
        id=uuid.uuid4(),
        email="stud@bennett.edu",
        password_hash=hash_password("studpass1"),
        full_name="Student",
        role="student",
    )

    # Non-member/student cannot be assigned as subject instructor
    with pytest.raises(ValueError, match="approved teacher"):
        svc.assign_subject_instructor(sess, subject_id=subj.id, user_id=teacher.id)

    # Admin assigns teacher, then links them to the subject
    svc.assign_member(sess, workspace_id=uni_ws.id, user_id=teacher.id, role="teacher")
    inst = svc.assign_subject_instructor(sess, subject_id=subj.id, user_id=teacher.id)
    assert inst.subject_id == subj.id

    # Admin generates student invite code (single use) -> student redeems and gets core courses
    invite = svc.create_student_invite_code(
        sess, workspace_id=uni_ws.id, program="BTech CSE", semester=5, max_uses=1
    )
    assert len(invite.code.rsplit("-", maxsplit=1)[1]) == 32
    mem = svc.redeem_student_invite_code(sess, code=invite.code, user=student)
    assert mem.role == "student"
    assert mem.program == "BTech CSE"
    assert mem.current_semester == 5
    assert invite.used_count == 1
    assert any(
        e.user_id == student.id and e.subject_id == subj.id and e.status == "active"
        for e in store["enrollments"]
    )

    # Exhausted or expired invite code is rejected
    with pytest.raises(ValueError, match="maximum usage"):
        svc.redeem_student_invite_code(sess, code=invite.code, user=student)

    expired = svc.create_student_invite_code(
        sess, workspace_id=uni_ws.id, program="BTech CSE", semester=5
    )
    expired.expires_at = datetime.now(UTC) - timedelta(hours=1)
    with pytest.raises(ValueError, match="expired"):
        svc.redeem_student_invite_code(sess, code=expired.code, user=student)


def test_workspace_quota_enforcement() -> None:
    sess, store = _fake_workspace_session()
    svc = WorkspaceService()
    cfg = Settings(max_upload_mb=25)

    u = User(
        id=uuid.uuid4(),
        email="learner@example.com",
        password_hash=hash_password("pass12345"),
        full_name="Learner",
        role="student",
    )
    ws = svc.ensure_personal_workspace(sess, u, settings=cfg)

    with pytest.raises(QuotaExceededError, match="25 MB"):
        svc.check_upload_quota(sess, ws.id, incoming_bytes=26 * 1024 * 1024, settings=cfg)

    # Simulate 95 MB used across 24 docs -> 10 MB more breaches 100 MB limit
    store["documents"].append(
        Document(
            id=uuid.uuid4(),
            workspace_id=ws.id,
            subject_id=uuid.uuid4(),
            title="Big Deck",
            doc_type="slides",
            source_filename="big.pdf",
            source_mime_type="application/pdf",
            file_sha256="a" * 64,
            file_size_bytes=95 * 1024 * 1024,
            source_storage_key="k1",
            total_pages=950,
            ingestion_status="ready",
        )
    )
    with pytest.raises(QuotaExceededError, match="storage limit"):
        svc.check_upload_quota(sess, ws.id, incoming_bytes=10 * 1024 * 1024, settings=cfg)

    with pytest.raises(QuotaExceededError, match="page limit"):
        svc.check_page_quota(sess, ws.id, added_pages=60)
