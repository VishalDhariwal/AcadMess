"""Authentication, password hashing, and access-scope primitives."""

from acadmess.auth.admin_sessions import (
    ADMIN_COOKIE_NAME,
    AdminSessionClaims,
    create_admin_session_token,
    verify_admin_session_token,
)
from acadmess.auth.passwords import hash_password, hash_token, verify_password
from acadmess.auth.policy import AccessDeniedError, AccessPolicy
from acadmess.auth.scope import AccessScope

__all__ = [
    "ADMIN_COOKIE_NAME",
    "AccessDeniedError",
    "AccessPolicy",
    "AccessScope",
    "AdminSessionClaims",
    "create_admin_session_token",
    "hash_password",
    "hash_token",
    "verify_admin_session_token",
    "verify_password",
]
