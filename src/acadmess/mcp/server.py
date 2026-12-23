"""FastMCP server exposing read-only academic tutoring tools and resources."""

import base64
import json
import logging
from collections.abc import Callable
from typing import Any, Literal

from mcp.server.auth.provider import TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ImageContent, TextContent

from acadmess.auth.scope import AccessScope
from acadmess.config import Settings, get_settings
from acadmess.db.session import session_scope
from acadmess.mcp.handlers import AcademicToolHandler
from acadmess.retrieval.factory import build_retrieval_service
from acadmess.storage.factory import build_storage_backend

logger = logging.getLogger(__name__)


def _count_response_tokens(text: str) -> tuple[int, str]:
    """Count tokens using tiktoken o200k_base when installed, else ~4 chars/token."""
    try:
        import tiktoken  # type: ignore[import-not-found]

        return len(tiktoken.get_encoding("o200k_base").encode(text)), "tiktoken"
    except ImportError:
        return max(1, len(text) // 4), "approx"


def _log_tool_tokens(tool_name: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Log the serialized payload size and token estimate for eval/telemetry."""
    serialized = json.dumps(payload, ensure_ascii=False, default=str)
    tokens, method = _count_response_tokens(serialized)
    logger.info(
        "[mcp] tool=%s response_chars=%d response_tokens=%d (%s)",
        tool_name,
        len(serialized),
        tokens,
        method,
    )
    return payload

TUTOR_INSTRUCTIONS = """\
You are connected to Acadmess, the student's personal course-aware academic knowledge base.
Follow these tutoring principles strictly:
1. Always discover BOTH courses (`list_subjects`) AND standalone Quick Upload documents
   (`list_quick_documents`) before saying no materials exist. Use `get_course_outline` before
   teaching a subject "from the beginning", or `read_quick_document` for Quick Upload files.
2. Scope searches with `subject` whenever the course is known. If `search_course_materials`
   returns `status: "ambiguous_subject"`, ask the student which course they mean instead of
   mixing slides from different subjects.
3. Prefer the teacher's exact definitions, notation, lecture ordering, and examples. Cite sources
   inline as `[Document Title, Slide/Page X]`.
4. Whenever a retrieved slide has `has_visuals: true` or `has_equations: true` and the question
   depends on a diagram, chart, table layout, or formula, call `get_slide_image` to inspect the
   original slide visually.
5. Distinguish clearly between:
   - **From your course material** (grounded in retrieved slides/pages),
   - **Supplementary explanation** (general background added to clarify), and
   - **Potential simplification or discrepancy** if a lecture slide appears imprecise.
6. If `evidence_strength` is `"low"` or `"none"`, state clearly that the uploaded materials do
   not cover the topic rather than pretending the slides support it.
7. For standalone research papers, reports, Jupyter notebooks, or images not tied to a subject,
   check `list_quick_documents` and read them directly with `read_quick_document` and
   `get_quick_document_image`."""


def create_mcp_server(
    handler: AcademicToolHandler,
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    streamable_http_path: str = "/mcp",
    stateless_http: bool = False,
    token_verifier: TokenVerifier | None = None,
    auth: AuthSettings | None = None,
    transport_security: TransportSecuritySettings | None = None,
) -> FastMCP:
    """Create and configure the Acadmess FastMCP server with all tools & resources."""
    mcp = FastMCP(
        name="acadmess",
        instructions=TUTOR_INSTRUCTIONS,
        host=host,
        port=port,
        streamable_http_path=streamable_http_path,
        stateless_http=stateless_http,
        token_verifier=token_verifier,
        auth=auth,
        transport_security=transport_security,
    )

    @mcp.tool()
    def list_subjects(term: str | None = None) -> dict[str, Any]:
        """List available academic courses/subjects with document and unit counts.

        Also reports `quick_document_count` for standalone Quick Upload files; call
        `list_quick_documents` to browse papers, reports, notebooks, or images.
        """
        return _log_tool_tokens("list_subjects", handler.list_subjects(term=term))

    @mcp.tool()
    def get_course_outline(subject: str) -> dict[str, Any]:
        """Retrieve a course's ordered lecture units, documents, and slide/page titles.

        `subject` may be either a subject code (e.g. 'CS401') or subject UUID.
        """
        return _log_tool_tokens("get_course_outline", handler.get_course_outline(subject=subject))

    @mcp.tool()
    def search_course_materials(
        query: str,
        subject: str | None = None,
        unit_order: int | None = None,
        doc_type: str | None = None,
        chunk_types: list[str] | None = None,
        limit: int = 8,
    ) -> dict[str, Any]:
        """Hybrid search (semantic + exact keyword/trigram + reranking) across course materials.

        Returns provenance citations, parent slide flags (`has_visuals`, `has_equations`),
        `evidence_strength`, and `ambiguous_subjects` when an unscoped query spans courses.
        """
        return _log_tool_tokens(
            "search_course_materials",
            handler.search_course_materials(
                query=query,
                subject=subject,
                unit_order=unit_order,
                doc_type=doc_type,
                chunk_types=chunk_types,
                limit=limit,
            ),
        )

    @mcp.tool()
    def search_visual_assets(
        query: str,
        subject: str | None = None,
        asset_types: list[str] | None = None,
        limit: int = 8,
    ) -> dict[str, Any]:
        """Search diagrams, charts, figures, and equations across uploaded course materials."""
        return _log_tool_tokens(
            "search_visual_assets",
            handler.search_visual_assets(
                query=query,
                subject=subject,
                asset_types=asset_types,
                limit=limit,
            ),
        )

    @mcp.tool()
    def get_slide_content(
        document_id: str,
        page_number: int,
        end_page: int | None = None,
    ) -> dict[str, Any]:
        """Retrieve full structured content (markdown, speaker notes, tables, visual metadata)
        for a slide/page or a small consecutive range (up to 8 pages).
        """
        return _log_tool_tokens(
            "get_slide_content",
            handler.get_slide_content(
                document_id=document_id,
                page_number=page_number,
                end_page=end_page,
            ),
        )

    @mcp.tool()
    def get_slide_image(
        page_id: str | None = None,
        asset_id: str | None = None,
        output_format: Literal["png", "webp"] = "webp",
    ) -> list[TextContent | ImageContent]:
        """Fetch rendered image of a full slide (`page_id`) or cropped visual (`asset_id`)."""
        meta, image_bytes, mime_type = handler.get_slide_image(
            page_id=page_id,
            asset_id=asset_id,
            output_format=output_format,
        )
        _log_tool_tokens("get_slide_image", meta)
        encoded = base64.b64encode(image_bytes).decode("ascii")
        return [
            TextContent(type="text", text=json.dumps(meta)),
            ImageContent(type="image", data=encoded, mimeType=mime_type),
        ]

    @mcp.tool()
    def get_related_slides(page_id: str, window: int = 2) -> dict[str, Any]:
        """Retrieve neighbouring slides/pages before and after `page_id` in lecture order."""
        return _log_tool_tokens(
            "get_related_slides",
            handler.get_related_slides(page_id=page_id, window=window),
        )

    @mcp.tool()
    def list_quick_documents() -> dict[str, Any]:
        """List standalone Quick Upload documents (papers, reports, notebooks, images)."""
        return _log_tool_tokens("list_quick_documents", handler.list_quick_documents())

    @mcp.tool()
    def read_quick_document(
        document_id: str,
        start_page: int = 1,
        end_page: int | None = None,
        query: str | None = None,
    ) -> dict[str, Any]:
        """Read extracted pages/sections of a Quick Upload document directly (no vector RAG).

        Pass `query` to filter matching pages/sections in longer documents, or paginate with
        `start_page` / `end_page`.
        """
        return _log_tool_tokens(
            "read_quick_document",
            handler.read_quick_document(
                document_id=document_id,
                start_page=start_page,
                end_page=end_page,
                query=query,
            ),
        )

    @mcp.tool()
    def get_quick_document_image(
        document_id: str,
        page_number: int = 1,
        asset_index: int | None = None,
        output_format: Literal["png", "webp"] = "webp",
    ) -> list[TextContent | ImageContent]:
        """Fetch a page image or extracted figure (`asset_index`) from Quick Upload."""
        meta, image_bytes, mime_type = handler.get_quick_document_image(
            document_id=document_id,
            page_number=page_number,
            asset_index=asset_index,
            output_format=output_format,
        )
        _log_tool_tokens("get_quick_document_image", meta)
        encoded = base64.b64encode(image_bytes).decode("ascii")
        return [
            TextContent(type="text", text=json.dumps(meta)),
            ImageContent(type="image", data=encoded, mimeType=mime_type),
        ]

    @mcp.resource("acadmess://subjects")
    def resource_subjects() -> str:
        """JSON listing of registered academic subjects."""
        return json.dumps(handler.list_subjects(), indent=2)

    @mcp.resource("acadmess://subjects/{subject_code}/outline")
    def resource_course_outline(subject_code: str) -> str:
        """JSON syllabus and lecture outline for a subject."""
        return json.dumps(handler.get_course_outline(subject=subject_code), indent=2)

    return mcp


def build_mcp_server(
    settings: Settings | None = None,
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    stateless_http: bool = False,
    scope_resolver: Callable[[], AccessScope] | None = None,
) -> FastMCP:
    """Build a ready-to-run FastMCP server wired to Postgres and local storage."""
    cfg = settings or get_settings()
    handler = AcademicToolHandler(
        session_provider=session_scope,
        storage=build_storage_backend(cfg),
        retrieval_service=build_retrieval_service(cfg),
        scope_resolver=scope_resolver,
    )
    return create_mcp_server(
        handler,
        host=host,
        port=port,
        stateless_http=stateless_http,
    )
