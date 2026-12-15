"""Database models and session helpers."""

from acadmess.db.base import Base
from acadmess.db.models import (
    DEFAULT_EMBEDDING_DIM,
    Chunk,
    CourseUnit,
    Document,
    IngestionJob,
    Page,
    StructuredTable,
    Subject,
    VisualAsset,
)
from acadmess.db.session import (
    check_database_extensions,
    create_db_engine,
    get_session_factory,
    session_scope,
)

__all__ = [
    "Base",
    "Chunk",
    "CourseUnit",
    "DEFAULT_EMBEDDING_DIM",
    "Document",
    "IngestionJob",
    "Page",
    "StructuredTable",
    "Subject",
    "VisualAsset",
    "check_database_extensions",
    "create_db_engine",
    "get_session_factory",
    "session_scope",
]
