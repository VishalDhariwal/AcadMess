"""SQLAlchemy engine and session management."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from acadmess.config import Settings, get_settings


def create_db_engine(settings: Settings | None = None) -> Engine:
    """Create a SQLAlchemy engine configured for PostgreSQL + pgvector."""
    cfg = settings or get_settings()
    return create_engine(cfg.database_url, pool_pre_ping=True)


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """Create a session factory bound to ``engine``."""
    target_engine = engine or create_db_engine()
    return sessionmaker(bind=target_engine, expire_on_commit=False)


@contextmanager
def session_scope(factory: sessionmaker[Session] | None = None) -> Iterator[Session]:
    """Provide a transactional database session scope."""
    session_factory = factory or get_session_factory()
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_extensions(engine: Engine) -> dict[str, bool]:
    """Verify database connectivity and required extensions (vector, pg_trgm)."""
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT extname FROM pg_extension WHERE extname IN ('vector', 'pg_trgm')")
        ).fetchall()
    installed = {row[0] for row in rows}
    return {
        "vector": "vector" in installed,
        "pg_trgm": "pg_trgm" in installed,
    }
