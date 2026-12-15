"""FastAPI application factory assembling REST routes, Inspector UI, and optional MCP."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from acadmess.api.auth import BearerAuthMiddleware
from acadmess.api.deps import ApiContainer
from acadmess.api.inspector_ui import router as ui_router
from acadmess.api.routes_auth import router as auth_router
from acadmess.api.routes_courses import router as courses_router
from acadmess.api.routes_documents import router as documents_router
from acadmess.mcp.handlers import AcademicToolHandler
from acadmess.mcp.server import create_mcp_server


def create_app(
    container: ApiContainer | None = None,
    *,
    mount_mcp: bool = True,
) -> FastAPI:
    """Create the FastAPI management application and optional mounted /mcp endpoint."""
    active_container = container or ApiContainer()
    mcp_server = None

    if mount_mcp:
        mcp_handler = AcademicToolHandler(
            session_provider=active_container.session_provider,
            storage=active_container.get_storage(),
            retrieval_service=active_container.get_retrieval_service(),
            context_service=active_container.context_service,
            course_service=active_container.course_service,
        )
        mcp_server = create_mcp_server(mcp_handler, streamable_http_path="/")

        @asynccontextmanager
        async def _lifespan(_app: FastAPI):
            async with mcp_server.session_manager.run():
                yield

        app = FastAPI(title="Acadmess API", version="0.1.0", lifespan=_lifespan)
    else:
        app = FastAPI(title="Acadmess API", version="0.1.0")

    app.state.container = active_container
    app.include_router(auth_router)
    app.include_router(courses_router)
    app.include_router(documents_router)
    app.include_router(ui_router)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    if mcp_server is not None:
        app.mount("/mcp", mcp_server.streamable_http_app())

    if active_container.settings.api_bearer_token:
        app.add_middleware(
            BearerAuthMiddleware,
            token=active_container.settings.api_bearer_token,
            protect_ui=active_container.settings.protect_ui,
        )

    return app
