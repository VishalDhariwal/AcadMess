"""Domain service for managing subjects, course units, and academic metadata."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.auth.scope import AccessScope
from acadmess.db.models import CourseUnit, Subject


class CourseService:
    """CRUD and lookup operations for subjects, semester offerings, and units."""

    def create_subject(
        self,
        session: Session,
        *,
        code: str,
        name: str,
        university: str = "Default",
        workspace_id: uuid.UUID | None = None,
        term: str | None = None,
        description: str | None = None,
        aliases: list[str] | None = None,
    ) -> Subject:
        normalized_code = code.strip().upper()
        normalized_uni = university.strip() or "Default"
        existing = self.get_subject_by_code(
            session,
            normalized_code,
            university=None if workspace_id is not None else normalized_uni,
            workspace_id=workspace_id,
        )
        if existing is not None:
            raise ValueError(
                f"Subject with code {normalized_code!r} at {normalized_uni!r} already exists."
            )

        subject = Subject(
            workspace_id=workspace_id,
            university=normalized_uni,
            code=normalized_code,
            name=name.strip(),
            term=term.strip() if term else None,
            description=description,
            aliases=aliases or [],
            syllabus_json={},
        )
        session.add(subject)
        session.flush()
        return subject

    def get_subject_by_code(
        self,
        session: Session,
        code: str,
        *,
        university: str | None = None,
        workspace_id: uuid.UUID | None = None,
        scope: AccessScope | None = None,
    ) -> Subject | None:
        normalized_code = code.strip().upper()
        stmt = select(Subject).where(Subject.code == normalized_code)
        if workspace_id is not None:
            stmt = stmt.where(Subject.workspace_id == workspace_id)
        elif university is not None:
            stmt = stmt.where(Subject.university == university.strip())
        elif scope is not None and scope.university:
            stmt = stmt.where(Subject.university == scope.university)

        if scope is not None and not scope.is_admin:
            if not scope.allowed_subject_ids:
                return None
            stmt = stmt.where(Subject.id.in_(scope.allowed_subject_ids))

        matches = list(session.scalars(stmt).all())
        if len(matches) > 1:
            raise ValueError(
                f"Multiple universities have subject {normalized_code!r}; specify university."
            )
        return matches[0] if matches else None

    def list_subjects(
        self,
        session: Session,
        *,
        term: str | None = None,
        university: str | None = None,
        workspace_id: uuid.UUID | None = None,
        scope: AccessScope | None = None,
    ) -> list[Subject]:
        stmt = select(Subject).order_by(Subject.university, Subject.code)
        if term:
            stmt = stmt.where(Subject.term == term)
        if workspace_id is not None:
            stmt = stmt.where(Subject.workspace_id == workspace_id)
        if university:
            stmt = stmt.where(Subject.university == university.strip())
        if scope is not None and not scope.is_admin:
            if not scope.allowed_subject_ids:
                return []
            stmt = stmt.where(Subject.id.in_(scope.allowed_subject_ids))
        return list(session.scalars(stmt).all())

    def create_unit(
        self,
        session: Session,
        *,
        subject_code: str,
        unit_order: int,
        title: str,
        summary: str | None = None,
        university: str | None = None,
        workspace_id: uuid.UUID | None = None,
    ) -> CourseUnit:
        subject = self.get_subject_by_code(
            session,
            subject_code,
            university=None if workspace_id is not None else university,
            workspace_id=workspace_id,
        )
        if subject is None:
            raise ValueError(f"Subject {subject_code!r} not found.")

        existing = self.get_unit_by_order(session, subject_id=subject.id, unit_order=unit_order)
        if existing is not None:
            raise ValueError(
                f"Unit order {unit_order} already exists for subject {subject.code}."
            )

        unit = CourseUnit(
            subject_id=subject.id,
            unit_order=unit_order,
            title=title.strip(),
            summary=summary,
        )
        session.add(unit)
        session.flush()
        return unit

    def get_unit_by_order(
        self, session: Session, *, subject_id, unit_order: int
    ) -> CourseUnit | None:
        stmt = select(CourseUnit).where(
            CourseUnit.subject_id == subject_id,
            CourseUnit.unit_order == unit_order,
        )
        return session.scalar(stmt)
