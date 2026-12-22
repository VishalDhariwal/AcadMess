"""Crisp inline SVG icon helpers and brand logo asset for the Acadmess SaaS UI."""

import base64
from functools import lru_cache
from pathlib import Path

_LOGO_ASSET_PATH = Path(__file__).resolve().parent / "assets" / "acadmess-logo.png"


@lru_cache(maxsize=1)
def brand_logo_data_uri() -> str:
    """Return the transparent Acadmess PNG logo as a cacheable data URI."""
    raw = _LOGO_ASSET_PATH.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/png;base64,{b64}"


def icon_brand_logo(size: int = 28) -> str:
    """Render the Acadmess brand logo at the requested square pixel dimension."""
    return (
        f'<img src="{brand_logo_data_uri()}" width="{size}" height="{size}" '
        f'alt="" aria-hidden="true" style="display:block;object-fit:contain;" />'
    )


def svg(path_body: str, size: int = 18) -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{path_body}</svg>'
    )


def icon_book(size: int = 18) -> str:
    return svg(
        '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/>'
        '<path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
        size,
    )


def icon_home(size: int = 18) -> str:
    return svg(
        '<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'
        '<polyline points="9 22 9 12 15 12 15 22"/>',
        size,
    )


def icon_file(size: int = 18) -> str:
    return svg(
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
        '<polyline points="14 2 14 8 20 8"/>',
        size,
    )


def icon_link(size: int = 18) -> str:
    return svg(
        '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>'
        '<path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
        size,
    )


def icon_settings(size: int = 18) -> str:
    return svg(
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83'
        'l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0'
        'v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83'
        'l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09'
        'A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83'
        'l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09'
        'a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83'
        'l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09'
        'a1.65 1.65 0 0 0-1.51 1z"/>',
        size,
    )


def icon_layers(size: int = 18) -> str:
    return svg(
        '<polygon points="12 2 2 7 12 12 22 7 12 2"/>'
        '<polyline points="2 17 12 22 22 17"/>'
        '<polyline points="2 12 12 17 22 12"/>',
        size,
    )


def icon_database(size: int = 18) -> str:
    return svg(
        '<ellipse cx="12" cy="5" rx="9" ry="3"/>'
        '<path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/>'
        '<path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>',
        size,
    )


def icon_users(size: int = 18) -> str:
    return svg(
        '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/>'
        '<circle cx="9" cy="7" r="4"/>'
        '<path d="M23 21v-2a4 4 0 0 0-3-3.87"/>'
        '<path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
        size,
    )


def icon_ticket(size: int = 18) -> str:
    return svg(
        '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2'
        'a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/>'
        '<path d="M13 5v2"/><path d="M13 17v2"/><path d="M13 11v2"/>',
        size,
    )


def icon_bell(size: int = 18) -> str:
    return svg(
        '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/>'
        '<path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
        size,
    )


def icon_search(size: int = 16) -> str:
    return svg('<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>', size)


def icon_upload(size: int = 16) -> str:
    return svg(
        '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        '<polyline points="17 8 12 3 7 8"/>'
        '<line x1="12" y1="3" x2="12" y2="15"/>',
        size,
    )


def icon_plus(size: int = 16) -> str:
    return svg('<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>', size)


def icon_menu(size: int = 18) -> str:
    return svg(
        '<line x1="3" y1="6" x2="21" y2="6"/>'
        '<line x1="3" y1="12" x2="21" y2="12"/>'
        '<line x1="3" y1="18" x2="21" y2="18"/>',
        size,
    )


def icon_dots(size: int = 16) -> str:
    return svg(
        '<circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>'
        '<circle cx="5" cy="12" r="1"/>',
        size,
    )


def icon_check(size: int = 13) -> str:
    return svg('<polyline points="20 6 9 17 4 12"/>', size)


def icon_arrow_right(size: int = 18) -> str:
    return svg('<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/>', size)


def icon_check_circle(size: int = 18) -> str:
    return svg(
        '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>'
        '<polyline points="22 4 12 14.01 9 11.01"/>',
        size,
    )


def icon_sparkles(size: int = 18) -> str:
    return svg(
        '<path d="m12 3 1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2z"/>'
        '<path d="m19 14 1.2 2.8L23 18l-2.8 1.2L19 22l-1.2-2.8L15 18l2.8-1.2z"/>',
        size,
    )


def icon_building(size: int = 18) -> str:
    return svg(
        '<rect x="3" y="3" width="18" height="18" rx="2"/>'
        '<path d="M9 21V9h6v12M3 9h6m6 0h6M9 14h.01M15 14h.01"/>',
        size,
    )


def icon_message_square(size: int = 18) -> str:
    return svg(
        '<path d="M21 15a4 4 0 0 1-4 4H7l-4 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z"/>',
        size,
    )


def icon_github(size: int = 18) -> str:
    return svg(
        '<path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61'
        'c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77'
        'A5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0'
        'C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78'
        'c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/>',
        size,
    )


def file_ext_badge(filename: str) -> str:
    lower = filename.lower()
    if lower.endswith(".pptx"):
        return '<span class="file-badge file-pptx">PPT</span>'
    if lower.endswith(".docx"):
        return '<span class="file-badge file-docx">DOC</span>'
    if lower.endswith(".ipynb"):
        return '<span class="file-badge file-ipynb">NB</span>'
    if lower.endswith((".png", ".jpg", ".jpeg", ".webp")):
        return '<span class="file-badge file-img">IMG</span>'
    return '<span class="file-badge file-pdf">PDF</span>'
