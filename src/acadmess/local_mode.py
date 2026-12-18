"""Local-mode single-owner initialization and short-lived MCP pairing codes."""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
import uuid
from typing import Any

from sqlalchemy import select, text

from acadmess.db.models import User, WorkspaceMembership

_PAIRING_LOCK = threading.Lock()
_PAIRING_TTL_SECONDS = 600


def ensure_local_owner(container: Any) -> tuple[uuid.UUID, uuid.UUID]:
    """Create or reuse the sole local owner and private workspace without credentials."""
    if container.settings.deployment_mode != "local":
        raise ValueError("Local identity initialization is only available in local mode.")

    with container.session_provider() as session:
        # Serialize first-run initialization across multiple web workers/processes.
        session.execute(text("SELECT pg_advisory_xact_lock(49177261)"))
        user = session.scalar(
            select(User)
            .where(User.email == "local-owner@acadmess.invalid")
            .limit(1)
        )
        if user is None:
            # Reuse the existing Local Edition owner created by earlier versions so
            # libraries and workspace membership remain attached to their records.
            user = session.scalar(select(User).order_by(User.created_at.asc()).limit(1))
        if user is None:
            user = container.user_service.create_user(
                session,
                email="local-owner@acadmess.invalid",
                password=secrets.token_urlsafe(48),
                full_name="Local Owner",
                role="personal",
            )
        user.is_active = True

        workspace = container.workspace_service.ensure_personal_workspace(
            session, user, settings=container.settings
        )
        workspace.is_active = True
        if container.settings.default_personal_max_storage_bytes <= 0:
            workspace.max_storage_bytes = 0
        if container.settings.default_personal_max_documents <= 0:
            workspace.max_documents = 0
        if container.settings.default_personal_max_pages <= 0:
            workspace.max_pages = 0
        membership = session.scalar(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace.id,
                WorkspaceMembership.user_id == user.id,
            )
        )
        if membership is None:
            container.workspace_service.assign_member(
                session,
                workspace_id=workspace.id,
                user_id=user.id,
                role="owner",
                status="active",
            )
        else:
            membership.role = "owner"
            membership.status = "active"
        return user.id, workspace.id


def issue_local_mcp_pairing_code(app: Any, user_id: uuid.UUID, workspace_id: uuid.UUID) -> str:
    """Issue a one-time local approval code for an external MCP OAuth login."""
    code = secrets.token_urlsafe(9)
    digest = hashlib.sha256(code.encode("ascii")).hexdigest()
    now = time.time()
    with _PAIRING_LOCK:
        pairings = getattr(app.state, "local_mcp_pairings", {})
        # Prune expired entries; keep up to 9 most recent active codes for this user
        # so a background refresh or second tab does not invalidate a copied code.
        active = {key: value for key, value in pairings.items() if value[2] > now}
        user_keys = [key for key, value in active.items() if value[0] == user_id]
        for stale_key in user_keys[:-9]:
            active.pop(stale_key, None)
        active[digest] = (user_id, workspace_id, now + _PAIRING_TTL_SECONDS)
        app.state.local_mcp_pairings = active
    return code


def consume_local_mcp_pairing_code(
    app: Any, code: str
) -> tuple[uuid.UUID, uuid.UUID] | None:
    """Consume a valid local approval code once, returning its user and workspace."""
    cleaned = code.strip()
    if not cleaned or len(cleaned) > 64:
        return None
    digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
    now = time.time()
    with _PAIRING_LOCK:
        pairings = getattr(app.state, "local_mcp_pairings", {})
        pairings = {key: value for key, value in pairings.items() if value[2] > now}
        pairing = pairings.pop(digest, None)
        app.state.local_mcp_pairings = pairings
    if pairing is None:
        return None
    user_id, workspace_id, expires_at = pairing
    if expires_at <= now:
        return None
    return user_id, workspace_id
