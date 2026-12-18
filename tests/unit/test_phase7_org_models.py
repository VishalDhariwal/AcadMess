"""Unit tests for Phase 7 multi-tenant models, security config, and password/scope helpers."""

import uuid

import pytest

from acadmess.auth import AccessScope, hash_password, hash_token, verify_password
from acadmess.config import Settings
from acadmess.db import Base
from acadmess.db.models import Enrollment, SemesterCourse, User
from acadmess.services.users import UserService


def test_production_mode_fails_closed_on_dev_toggles() -> None:
    with pytest.raises(ValueError, match="loopback"):
        Settings(
            env_mode="dev",
            dev_owner_mode=True,
            public_base_url="https://public.example.com",
        )

    with pytest.raises(ValueError, match="ACADMESS_ALLOW_SELF_SCOPE"):
        Settings(
            env_mode="production",
            allow_self_scope=True,
            stdio_owner_mode=False,
            session_secret="a" * 40,
        )

    with pytest.raises(ValueError, match="ACADMESS_STDIO_OWNER_MODE"):
        Settings(
            env_mode="production",
            allow_self_scope=False,
            stdio_owner_mode=True,
            session_secret="f6ec4b5ab67d829bf3397d120c80b145a925e2c6b7d0a13f",
        )

    with pytest.raises(ValueError, match="ACADMESS_DEV_OWNER_MODE"):
        Settings(
            env_mode="production",
            allow_self_scope=False,
            stdio_owner_mode=False,
            dev_owner_mode=True,
            session_secret="f6ec4b5ab67d829bf3397d120c80b145a925e2c6b7d0a13f",
        )

    with pytest.raises(ValueError, match="ACADMESS_SESSION_SECRET"):
        Settings(
            env_mode="production",
            allow_self_scope=False,
            stdio_owner_mode=False,
            session_secret="short",
            public_base_url="https://acadmess.example.com",
        )

    hardened = Settings(
        env_mode="production",
        org_mode=False,
        allow_self_scope=False,
        stdio_owner_mode=False,
        session_secret="f6ec4b5ab67d829bf3397d120c80b145a925e2c6b7d0a13f",
        public_base_url="https://acadmess.example.com",
        database_url=(
            "postgresql+psycopg://acadmess:"
            "92aa8c6a5a17b30c84b975c7d42e1086f6ec4b5ab67d829bf3397d120c80b145@db.example.com:5432/acadmess"
        ),
        ingestion_mode="external",
    )
    assert hardened.env_mode == "production"

    with pytest.raises(ValueError, match="ACADMESS_PUBLIC_BASE_URL"):
        Settings(
            env_mode="production",
            allow_self_scope=False,
            session_secret="f6ec4b5ab67d829bf3397d120c80b145a925e2c6b7d0a13f",
            public_base_url="http://127.0.0.1:8080",
            database_url=(
                "postgresql+psycopg://acadmess:"
                "92aa8c6a5a17b30c84b975c7d42e1086f6ec4b5ab67d829bf3397d120c80b145@db.example.com:5432/acadmess"
            ),
            ingestion_mode="external",
        )

    private_db_password = "short-private-db-password"
    with pytest.raises(ValueError, match="ACADMESS_DATABASE_URL") as exc:
        Settings(
            env_mode="production",
            allow_self_scope=False,
            session_secret="f6ec4b5ab67d829bf3397d120c80b145a925e2c6b7d0a13f",
            public_base_url="https://acadmess.example.com",
            database_url=(
                f"postgresql+psycopg://acadmess:{private_db_password}"
                "@db.example.com:5432/acadmess"
            ),
            ingestion_mode="external",
        )
    assert private_db_password not in str(exc.value)


def test_scrypt_password_and_sha256_token_hashing() -> None:
    hashed = hash_password("correct-horse-battery")
    assert hashed.startswith("scrypt$")
    assert verify_password("correct-horse-battery", hashed) is True
    assert verify_password("wrong-password", hashed) is False
    assert verify_password("anything", "invalid-format") is False

    with pytest.raises(ValueError, match="at least 6 characters"):
        hash_password("123")

    t1 = hash_token("secret-token-abc")
    assert t1 == hash_token("secret-token-abc")
    assert t1 != "secret-token-abc"
    assert len(t1) == 64


def test_access_scope_enforces_subject_allowlist() -> None:
    s1 = uuid.uuid4()
    s2 = uuid.uuid4()

    owner = AccessScope.owner_unrestricted()
    assert owner.allows_subject(s1) is True
    assert owner.allows_subject(s2) is True
    assert owner.include_unpublished is True

    student = AccessScope.student(
        user_id=uuid.uuid4(),
        university="Bennett",
        program="B.Tech CSE",
        semester=5,
        allowed_subject_ids={s1},
    )
    assert student.allows_subject(s1) is True
    assert student.allows_subject(s2) is False
    assert student.include_unpublished is False

    empty_student = AccessScope.student(
        user_id=uuid.uuid4(),
        university="Bennett",
        program="B.Tech CSE",
        semester=5,
        allowed_subject_ids=set(),
    )
    assert empty_student.allows_subject(s1) is False


def test_phase7_tables_registered_in_metadata() -> None:
    expected = {
        "users",
        "semester_courses",
        "enrollments",
        "oauth_clients",
        "oauth_codes",
        "oauth_tokens",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_sync_testing_enrollments_assigns_core_and_chosen_electives() -> None:
    user = User(
        id=uuid.uuid4(),
        email="s5@uni.edu",
        password_hash=hash_password("pass1234"),
        full_name="Student Five",
        role="student",
    )
    core_id = uuid.uuid4()
    elec_a = uuid.uuid4()
    elec_b = uuid.uuid4()
    old_sem1 = uuid.uuid4()

    offerings = [
        SemesterCourse(
            university="Bennett",
            program="CSE",
            semester=5,
            subject_id=core_id,
            is_elective=False,
        ),
        SemesterCourse(
            university="Bennett",
            program="CSE",
            semester=5,
            subject_id=elec_a,
            is_elective=True,
        ),
        SemesterCourse(
            university="Bennett",
            program="CSE",
            semester=5,
            subject_id=elec_b,
            is_elective=True,
        ),
    ]
    existing_enr = Enrollment(
        user_id=user.id,
        subject_id=old_sem1,
        role_in_course="student",
        status="active",
    )

    class _FakeScalars:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

    class _FakeSess:
        def __init__(self):
            self.added = []

        def scalars(self, stmt):
            sql = str(stmt)
            if "FROM semester_courses" in sql:
                return _FakeScalars(offerings)
            return _FakeScalars([existing_enr])

        def add(self, obj):
            self.added.append(obj)

        def flush(self):
            pass

    svc = UserService()
    active = svc.sync_testing_enrollments(
        _FakeSess(),
        user=user,
        university="Bennett",
        program="CSE",
        semester=5,
        elective_subject_ids=[elec_a],
    )
    active_ids = {e.subject_id for e in active}
    assert active_ids == {core_id, elec_a}
    assert existing_enr.status == "dropped"
    assert user.current_semester == 5
