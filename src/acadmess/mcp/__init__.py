"""MCP interface exposing read-only academic knowledge tools and resources."""

from acadmess.mcp.handlers import AcademicToolHandler
from acadmess.mcp.server import TUTOR_INSTRUCTIONS, build_mcp_server, create_mcp_server

__all__ = [
    "AcademicToolHandler",
    "TUTOR_INSTRUCTIONS",
    "build_mcp_server",
    "create_mcp_server",
]
