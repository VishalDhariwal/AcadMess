"""Domain service for managing subjects, course units, and academic metadata."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.db.models import CourseUnit, Subject


class CourseService:
    """CRUD and lookup operations for subjects and ordered course units."""

    def create_subject(
        self,
        session: Session,
        *,
        code: str,
        name: str,
        term: str | None = None,
        description: str | None = None,
        aliases: list[str] | None = None,
    ) -> Subject:
        normalized_code = code.strip().upper()
        existing = self.get_subject_by_code(session, normalized_code)
        if existing is not None:
            raise ValueError(f"Subject with code {normalized_code!r} already exists.")

        subject = Subject(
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

    def get_subject_by_code(self, session: Session, code: str) -> Subject | None:
        normalized_code = code.strip().upper()
        stmt = select(Subject).where(Subject.code == normalized_code)
        return session.scalar(stmt)

    def list_subjects(self, session: Session, *, term: str | None = None) -> list[Subject]:
        stmt = select(Subject).order_by(Subject.code)
        if term:
            stmt = stmt.where(Subject.term == term)
        return list(session.scalars(stmt).all())

    def create_unit(
        self,
        session: Session,
        *,
        subject_code: str,
        unit_order: int,
        title: str,
        summary: str | None = None,
    ) -> CourseUnit:
        subject = self.get_subject_by_code(session, subject_code)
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
