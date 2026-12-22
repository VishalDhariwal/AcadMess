"""User account lookup and creation service."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.auth.passwords import hash_password, verify_password
from acadmess.db.models import User


class UserService:
    """Manages local and personal user accounts."""

    def create_user(
        self,
        session: Session,
        *,
        email: str,
        password: str,
        full_name: str,
        role: str = "personal",
        university: str | None = None,
        program: str | None = None,
        current_semester: int | None = None,
    ) -> User:
        normalized_email = email.strip().lower()
        if self.get_by_email(session, normalized_email) is not None:
            raise ValueError(f"User with email {normalized_email!r} already exists.")
        if role not in {"admin", "personal"}:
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
