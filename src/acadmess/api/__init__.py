"""FastAPI management API and Slide Inspector UI."""

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer

__all__ = ["ApiContainer", "create_app"]
