"""MCP TokenVerifier and per-request AccessScope resolution."""

import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from sqlalchemy.orm import Session

from acadmess.auth.oauth_server import AcadmessOAuthProvider
from acadmess.auth.policy import AccessDeniedError, AccessPolicy
from acadmess.auth.scope import AccessScope
from acadmess.config import Settings


class AcadmessTokenVerifier(TokenVerifier):
    """Validates OAuth Bearer tokens against PostgreSQL without leaking auth internals."""

    def __init__(self, provider: AcadmessOAuthProvider) -> None:
        self.provider = provider

    async def verify_token(self, token: str) -> AccessToken | None:
        return await self.provider.load_access_token(token)


def build_http_scope_resolver(
    *,
    session_provider: Callable[[], AbstractContextManager[Session]],
    settings: Settings,
) -> Callable[[], AccessScope]:
    """Resolve AccessScope from the active OAuth AccessToken on HTTP MCP requests."""

    def _resolve() -> AccessScope:
        access_token = get_access_token()
        if access_token is not None and access_token.subject:
            user_uuid = uuid.UUID(access_token.subject)
            raw_ws = (access_token.claims or {}).get("workspace_ids") or []
            ws_filter = [uuid.UUID(str(w)) for w in raw_ws] if raw_ws else None
            with session_provider() as session:
                return AccessPolicy.resolve_scope_for_user(
                    session, user_uuid, workspace_ids=ws_filter
                )

        if settings.dev_owner_mode and settings.env_mode == "dev":
            return AccessScope.owner_unrestricted()

        raise AccessDeniedError("Authenticated OAuth token required.")

    return _resolve
