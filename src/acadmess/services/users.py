"""User, admin bootstrapping, and student-to-course enrollment service."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.auth.passwords import hash_password, verify_password
from acadmess.db.models import Enrollment, SemesterCourse, Subject, User


class UserService:
    """Manages admin/student users and explicit course enrollments."""

    def create_user(
        self,
        session: Session,
        *,
        email: str,
        password: str,
        full_name: str,
        role: str = "student",
        university: str | None = None,
        program: str | None = None,
        current_semester: int | None = None,
    ) -> User:
        normalized_email = email.strip().lower()
        if self.get_by_email(session, normalized_email) is not None:
            raise ValueError(f"User with email {normalized_email!r} already exists.")
        if role not in {"admin", "teacher", "faculty", "student", "personal"}:
            raise ValueError(f"Invalid role {role!r}.")
        if current_semester is not None and not (1 <= current_semester <= 8):
            raise ValueError("current_semester must be between 1 and 8.")

        user = User(
            email=normalized_email,
            password_hash=hash_password(password),
            full_name=full_name.strip(),
            role=role,
            university=university.strip() if university else None,
            program=program.strip() if program else None,
            current_semester=current_semester,
            is_active=True,
        )
        session.add(user)
        session.flush()
        return user

    def authenticate(self, session: Session, *, email: str, password: str) -> User | None:
        user = self.get_by_email(session, email)
        if user is None or not user.is_active:
            return None
        if not verify_password(password, user.password_hash):
            return None
        return user

    def get_by_email(self, session: Session, email: str) -> User | None:
        return session.scalar(select(User).where(User.email == email.strip().lower()))

    def get_by_id(self, session: Session, user_id) -> User | None:
        return session.scalar(select(User).where(User.id == user_id))

    def list_users(self, session: Session, *, role: str | None = None) -> list[User]:
        stmt = select(User).order_by(User.role.asc(), User.email.asc())
        if role:
            stmt = stmt.where(User.role == role)
        return list(session.scalars(stmt).all())

    def enroll_user(
        self,
        session: Session,
        *,
        email: str,
        subject_code: str,
        university: str = "Default",
        role_in_course: str = "student",
        status: str = "active",
    ) -> Enrollment:
        user = self.get_by_email(session, email)
        if user is None:
            raise ValueError(f"User {email!r} not found.")
        subject = session.scalar(
            select(Subject).where(
                Subject.university == university.strip(),
                Subject.code == subject_code.strip().upper(),
            )
        )
        if subject is None:
            raise ValueError(
                f"Subject {subject_code!r} at university {university!r} not found."
            )

        existing = session.scalar(
            select(Enrollment).where(
                Enrollment.user_id == user.id,
                Enrollment.subject_id == subject.id,
            )
        )
        if existing is not None:
            existing.role_in_course = role_in_course
            existing.status = status
            session.flush()
            return existing

        enrollment = Enrollment(
            user_id=user.id,
            subject_id=subject.id,
            role_in_course=role_in_course,
            status=status,
        )
        session.add(enrollment)
        session.flush()
        return enrollment

    def sync_testing_enrollments(
        self,
        session: Session,
        *,
        user: User,
        university: str,
        program: str,
        semester: int,
        elective_subject_ids: list | None = None,
    ) -> list[Enrollment]:
        """Replace active testing enrollments based on DB semester_courses offerings."""
        if not (1 <= semester <= 8):
            raise ValueError("semester must be between 1 and 8.")
        uni = university.strip()
        prog = program.strip()
        user.university = uni
        user.program = prog
        user.current_semester = semester

        offerings = list(
            session.scalars(
                select(SemesterCourse).where(
                    SemesterCourse.university == uni,
                    SemesterCourse.program == prog,
                    SemesterCourse.semester == semester,
                )
            ).all()
        )
        elective_set = set(elective_subject_ids or [])
        target_subject_ids = {
            o.subject_id
            for o in offerings
            if (not o.is_elective) or (o.subject_id in elective_set)
        }

        existing = list(
            session.scalars(
                select(Enrollment).where(Enrollment.user_id == user.id)
            ).all()
        )
        by_subject = {e.subject_id: e for e in existing}

        for subj_id, enr in by_subject.items():
            enr.status = "active" if subj_id in target_subject_ids else "dropped"

        for subj_id in target_subject_ids:
            if subj_id not in by_subject:
                enr = Enrollment(
                    user_id=user.id,
                    subject_id=subj_id,
                    role_in_course="student",
                    status="active",
                )
                session.add(enr)
                by_subject[subj_id] = enr

        session.flush()
        return [e for e in by_subject.values() if e.status == "active"]
