"""Authentication, password hashing, and access-scope primitives."""

from acadmess.auth.admin_sessions import (
    ADMIN_COOKIE_NAME,
    AdminSessionClaims,
    create_admin_session_token,
    verify_admin_session_token,
)
from acadmess.auth.oauth_server import (
    AcadmessOAuthProvider,
    PendingAuthTx,
    decode_auth_tx,
    encode_auth_tx,
)
from acadmess.auth.passwords import hash_password, hash_token, verify_password
from acadmess.auth.policy import AccessDeniedError, AccessPolicy
from acadmess.auth.scope import AccessScope
from acadmess.auth.verifier import AcadmessTokenVerifier, build_http_scope_resolver

__all__ = [
    "ADMIN_COOKIE_NAME",
    "AcadmessOAuthProvider",
    "AcadmessTokenVerifier",
    "AccessDeniedError",
    "AccessPolicy",
    "AccessScope",
    "AdminSessionClaims",
    "PendingAuthTx",
    "build_http_scope_resolver",
    "create_admin_session_token",
    "decode_auth_tx",
    "encode_auth_tx",
    "hash_password",
    "hash_token",
    "verify_admin_session_token",
    "verify_password",
]
