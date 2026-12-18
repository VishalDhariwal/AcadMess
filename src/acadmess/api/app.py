"""FastAPI application factory assembling REST routes, Inspector UI, OAuth, and MCP."""

from contextlib import asynccontextmanager
from urllib.parse import urlparse, urlsplit

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from mcp.server.auth.routes import create_auth_routes, create_protected_resource_routes
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import AnyHttpUrl
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from acadmess.api.auth import BearerAuthMiddleware
from acadmess.api.deps import ApiContainer
from acadmess.api.inspector_ui import router as ui_router
from acadmess.api.resource_middleware import (
    SensitiveRequestRateLimitMiddleware,
    UploadRequestSizeLimitMiddleware,
)
from acadmess.api.routes_auth import router as auth_router
from acadmess.api.routes_courses import router as courses_router
from acadmess.api.routes_documents import router as documents_router
from acadmess.api.routes_groups import router as groups_router
from acadmess.api.routes_oauth import router as oauth_router
from acadmess.api.routes_workspaces import router as workspaces_router
from acadmess.auth.oauth_server import AcadmessOAuthProvider
from acadmess.auth.verifier import AcadmessTokenVerifier, build_http_scope_resolver
from acadmess.mcp.handlers import AcademicToolHandler
from acadmess.mcp.server import create_mcp_server


class LocalOriginProtectionMiddleware:
    """Reject cross-origin browser writes before auth/rate-limit/database middleware."""

    def __init__(self, app: ASGIApp, *, enabled: bool) -> None:
        self.app = app
        self.enabled = enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.enabled and scope["type"] == "http" and scope.get("method") in {
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
        }:
            headers = {
                name.decode("latin-1").lower(): value.decode("latin-1")
                for name, value in scope.get("headers", [])
            }
            origin = headers.get("origin")
            fetch_site = headers.get("sec-fetch-site", "").lower()
            request_host = headers.get("host", "").casefold()
            forwarded_proto = headers.get("x-forwarded-proto", "").split(",", 1)[0]
            request_scheme = (forwarded_proto or scope.get("scheme", "http")).casefold()
            from_local_gateway = headers.get("x-acadmess-local-gateway") == "1"
            blocked = fetch_site == "cross-site" and not origin
            if origin:
                parsed_origin = urlsplit(origin)
                blocked = (
                    not parsed_origin.netloc
                    or parsed_origin.netloc.casefold() != request_host
                    or (
                        not from_local_gateway
                        and parsed_origin.scheme.casefold() != request_scheme
                    )
                )
            if blocked:
                response = JSONResponse(
                    {"detail": "Cross-origin requests are not allowed in local mode."},
                    status_code=403,
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def create_app(
    container: ApiContainer | None = None,
    *,
    mount_mcp: bool = True,
) -> FastAPI:
    """Create the FastAPI management application and optional mounted /mcp endpoint."""
    active_container = container or ApiContainer()
    cfg = active_container.settings
    oauth_provider = AcadmessOAuthProvider(
        session_provider=active_container.session_provider,
        settings=cfg,
    )
    mcp_server = None
    auth_settings: AuthSettings | None = None
    oauth_enabled = cfg.org_mode or cfg.env_mode == "production" or not cfg.dev_owner_mode

    if mount_mcp:
        if oauth_enabled:
            base_url = cfg.public_base_url.rstrip("/")
            auth_settings = AuthSettings(
                issuer_url=AnyHttpUrl(base_url),
                resource_server_url=AnyHttpUrl(f"{base_url}/mcp"),
                validate_token_resource=False,
                client_registration_options=ClientRegistrationOptions(enabled=True),
                revocation_options=RevocationOptions(enabled=True),
            )
            token_verifier = AcadmessTokenVerifier(oauth_provider)
            scope_resolver = build_http_scope_resolver(
                session_provider=active_container.session_provider,
                settings=cfg,
            )
        else:
            token_verifier = None
            scope_resolver = None

        mcp_handler = AcademicToolHandler(
            session_provider=active_container.session_provider,
            storage=active_container.get_storage(),
            retrieval_service=active_container.get_retrieval_service(),
            context_service=active_container.context_service,
            course_service=active_container.course_service,
            scope_resolver=scope_resolver,
        )
        parsed_base = urlparse(cfg.public_base_url)
        allowed_hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*", "testserver"]
        if parsed_base.netloc and parsed_base.netloc not in allowed_hosts:
            allowed_hosts.append(parsed_base.netloc)
        transport_sec = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=allowed_hosts,
        )

        mcp_server = create_mcp_server(
            mcp_handler,
            streamable_http_path="/",
            token_verifier=token_verifier,
            auth=auth_settings,
            transport_security=transport_sec,
        )

        @asynccontextmanager
        async def _lifespan(_app: FastAPI):
            try:
                async with mcp_server.session_manager.run():
                    yield
            finally:
                active_container.shutdown_worker()

        app = FastAPI(title="Acadmess API", version="0.1.0", lifespan=_lifespan)
    else:
        @asynccontextmanager
        async def _lifespan(_app: FastAPI):
            try:
                yield
            finally:
                active_container.shutdown_worker()

        app = FastAPI(title="Acadmess API", version="0.1.0", lifespan=_lifespan)

    app.state.container = active_container
    app.state.oauth_provider = oauth_provider
    app.include_router(auth_router)
    app.include_router(oauth_router)
    app.include_router(courses_router)
    app.include_router(documents_router)
    app.include_router(workspaces_router)
    app.include_router(groups_router)
    app.include_router(ui_router)

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        # Existing SSR pages still contain inline scripts, event handlers and styles.
        # Enforce structural restrictions now; evaluate a strict script/style policy
        # in report-only mode before migrating those pages to nonces or static assets.
        form_action = (
            "form-action 'self' https: http://localhost:* http://127.0.0.1:*"
            if request.url.path.startswith("/oauth/")
            else "form-action 'self'"
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            f"object-src 'none'; base-uri 'self'; frame-ancestors 'none'; {form_action}",
        )
        response.headers.setdefault(
            "Content-Security-Policy-Report-Only",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
            f"object-src 'none'; base-uri 'self'; frame-ancestors 'none'; {form_action}; "
            "worker-src 'self' blob:; media-src 'self' blob:",
        )
        return response

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    if oauth_enabled and auth_settings is not None:
        app.router.routes.extend(
            create_auth_routes(
                provider=oauth_provider,
                issuer_url=auth_settings.issuer_url,
                client_registration_options=auth_settings.client_registration_options,
                revocation_options=auth_settings.revocation_options,
            )
        )
        app.router.routes.extend(
            create_protected_resource_routes(
                resource_url=auth_settings.resource_server_url,  # type: ignore[arg-type]
                authorization_servers=[auth_settings.issuer_url],
                scopes_supported=auth_settings.required_scopes,
            )
        )

    if mcp_server is not None:
        app.mount("/mcp", mcp_server.streamable_http_app())

    if cfg.api_bearer_token:
        app.add_middleware(
            BearerAuthMiddleware,
            token=cfg.api_bearer_token,
            protect_ui=cfg.protect_ui,
            protect_mcp=not oauth_enabled,
        )

    app.add_middleware(
        UploadRequestSizeLimitMiddleware,
        max_request_bytes=cfg.max_request_body_mb * 1024 * 1024,
    )
    app.add_middleware(SensitiveRequestRateLimitMiddleware)

    if cfg.deployment_mode == "local":
        local_hosts = ["localhost", "127.0.0.1", "[::1]", "testserver"]
        public_hostname = urlparse(cfg.public_base_url).hostname
        if public_hostname and public_hostname not in local_hosts:
            local_hosts.append(public_hostname)
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=local_hosts)
    app.add_middleware(
        LocalOriginProtectionMiddleware,
        enabled=cfg.deployment_mode == "local",
    )

    return app
