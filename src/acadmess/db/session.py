"""SQLAlchemy engine and session management."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from acadmess.config import Settings, get_settings


@lru_cache(maxsize=8)
def _cached_engine(database_url: str) -> Engine:
    """Return a shared, pooled SQLAlchemy engine per database URL."""
    kwargs: dict[str, Any] = {"pool_pre_ping": True}
    if not database_url.startswith("sqlite"):
        kwargs.update(pool_size=10, max_overflow=20, pool_recycle=1800)
    return create_engine(database_url, **kwargs)


@lru_cache(maxsize=8)
def _cached_session_factory(database_url: str) -> sessionmaker[Session]:
    """Return a shared sessionmaker bound to the cached engine for ``database_url``."""
    return sessionmaker(bind=_cached_engine(database_url), expire_on_commit=False)


def create_db_engine(settings: Settings | None = None) -> Engine:
    """Return the pooled SQLAlchemy engine configured for PostgreSQL + pgvector."""
    cfg = settings or get_settings()
    return _cached_engine(cfg.database_url)


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """Return a session factory bound to ``engine`` (or the shared default pool)."""
    if engine is not None:
        return sessionmaker(bind=engine, expire_on_commit=False)
    return _cached_session_factory(get_settings().database_url)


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
