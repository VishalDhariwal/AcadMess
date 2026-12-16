"""UI components and styling package for Acadmess."""

from acadmess.api.ui.components import (
    esc,
    fmt_date,
    render_app_shell,
    subject_color_class,
)
from acadmess.api.ui.styles import UI_CSS

__all__ = [
    "UI_CSS",
    "esc",
    "fmt_date",
    "render_app_shell",
    "subject_color_class",
]
