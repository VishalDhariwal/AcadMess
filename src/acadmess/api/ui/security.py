"""Helpers for safely embedding structured data in server-rendered HTML."""

import json


def json_for_html_script(value: object) -> str:
    """Serialize JSON so user data cannot terminate an HTML script element."""
    serialized = json.dumps(value, ensure_ascii=True)
    return (
        serialized.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
