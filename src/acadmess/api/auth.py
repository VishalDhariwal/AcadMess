"""Bearer token ASGI authentication middleware for /api and /mcp endpoints."""

import hmac

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class BearerAuthMiddleware:
    """Enforces Bearer auth on protected paths when ``token`` is configured."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        token: str | None,
        protect_ui: bool = False,
        protect_mcp: bool = True,
    ) -> None:
        self.app = app
        self.token = token.strip() if token else None
        self.protect_ui = protect_ui
        self.protect_mcp = protect_mcp

    def _requires_auth(self, path: str) -> bool:
        if not self.token:
            return False
        if (
            path in {"/", "/healthz", "/ui", "/dashboard"}
            or path == "/app"
            or path in {"/login", "/signup", "/logout", "/join"}
            or path.startswith("/portal/")
            or path.startswith("/admin/")
            or path.startswith("/oauth/")
        ):
            return False
        if path.startswith("/.well-known/") or path in {
            "/register",
            "/authorize",
            "/token",
            "/revoke",
        }:
            return False
        if path.startswith("/api"):
            return True
        if self.protect_mcp and path.startswith("/mcp"):
            return True
        if self.protect_ui:
            return True
        return False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if not self._requires_auth(path):
            await self.app(scope, receive, send)
            return

        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }
        auth_header = headers.get("authorization", "")
        scheme, _, provided = auth_header.partition(" ")

        if (
            scheme.lower() != "bearer"
            or not provided
            or not hmac.compare_digest(provided.strip(), self.token or "")
        ):
            resp = JSONResponse(
                {"detail": "Unauthorized: valid Bearer token required."},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return

        await self.app(scope, receive, send)
