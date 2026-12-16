"""Signed HttpOnly cookie helpers for admin web sessions."""

import base64
import hashlib
import hmac
import json
import time
import uuid

from pydantic import BaseModel

ADMIN_COOKIE_NAME = "acadmess_admin_session"


class AdminSessionClaims(BaseModel):
    """Verified claims extracted from an admin session cookie."""

    user_id: uuid.UUID
    role: str
    exp: int


def _sign(payload_b64: str, secret: str) -> str:
    mac = hmac.new(
        secret.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(mac).decode("ascii").rstrip("=")


def create_admin_session_token(
    *,
    user_id: uuid.UUID,
    role: str,
    secret: str,
    ttl_seconds: int = 43200,
) -> str:
    """Create a signed, expiring session token for the admin dashboard."""
    payload = {
        "uid": str(user_id),
        "role": role,
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = _sign(payload_b64, secret)
    return f"{payload_b64}.{sig}"


def verify_admin_session_token(token: str, secret: str) -> AdminSessionClaims | None:
    """Verify signature and expiry of an admin session token."""
    try:
        payload_b64, sig = token.split(".", 1)
        expected_sig = _sign(payload_b64, secret)
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        exp = int(data["exp"])
        if exp < int(time.time()):
            return None
        return AdminSessionClaims(
            user_id=uuid.UUID(data["uid"]),
            role=str(data["role"]),
            exp=exp,
        )
    except Exception:
        return None
