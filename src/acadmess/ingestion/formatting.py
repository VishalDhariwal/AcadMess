"""Shared formatting and normalization helpers for document parsers."""

import re


def strip_nul_bytes(text: str | None) -> str | None:
    """Remove NUL (0x00) bytes disallowed by PostgreSQL text/varchar columns."""
    if text is None:
        return None
    return text.replace("\x00", "")


def normalize_whitespace(text: str) -> str:
    """Collapse noisy spacing while preserving paragraph breaks."""
    text = text.replace("\x00", "")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    cleaned: list[str] = []
    blank_run = 0
    for line in lines:
        if not line:
            blank_run += 1
            if blank_run <= 1 and cleaned:
                cleaned.append("")
        else:
            blank_run = 0
            cleaned.append(line)
    return "\n".join(cleaned).strip()


def table_to_markdown(headers: list[str], rows: list[list[str]]) -> str:
    """Format table headers and rows into a GitHub-flavored Markdown table."""
    col_count = max(
        [len(headers)] + [len(row) for row in rows],
        default=0,
    )
    if col_count == 0:
        return ""

    def pad(cells: list[str]) -> list[str]:
        escaped = [cell.replace("\n", " ").replace("|", "\\|").strip() for cell in cells]
        return escaped + [""] * (col_count - len(escaped))

    hdr = pad(headers) if headers else [f"Col {idx + 1}" for idx in range(col_count)]
    sep = ["---"] * col_count
    lines = [
        "| " + " | ".join(hdr) + " |",
        "| " + " | ".join(sep) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(pad(row)) + " |")
    return "\n".join(lines)


def build_table_summary(caption: str | None, headers: list[str], rows: list[list[str]]) -> str:
    """Create a concise searchable text summary of a structured table."""
    parts: list[str] = []
    if caption:
        parts.append(f"Table: {caption}")
    if headers:
        parts.append("Columns: " + ", ".join(h for h in headers if h))
    parts.append(f"Rows: {len(rows)}")
    preview_rows = [
        ", ".join(cell for cell in row if cell) for row in rows[:3] if any(row)
    ]
    if preview_rows:
        parts.append("Sample entries: " + " | ".join(preview_rows))
    return ". ".join(parts)
