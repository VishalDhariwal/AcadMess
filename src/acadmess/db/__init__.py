"""Database models and session helpers."""

from acadmess.db.base import Base
from acadmess.db.models import (
    DEFAULT_EMBEDDING_DIM,
    Chunk,
    CourseUnit,
    Document,
    Enrollment,
    IngestionJob,
    OAuthClient,
    OAuthCode,
    OAuthToken,
    Page,
    SemesterCourse,
    StructuredTable,
    Subject,
    User,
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
    "Enrollment",
    "IngestionJob",
    "OAuthClient",
    "OAuthCode",
    "OAuthToken",
    "Page",
    "SemesterCourse",
    "StructuredTable",
    "Subject",
    "User",
    "VisualAsset",
    "check_database_extensions",
    "create_db_engine",
    "get_session_factory",
    "session_scope",
]
