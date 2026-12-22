"""Read-only Jupyter Notebook (.ipynb) parser for Subjects and Quick Upload."""

import base64
import binascii
import json
import re
from pathlib import Path
from typing import Any

from acadmess.ingestion.models import ExtractedAsset, ExtractedDocument, ExtractedPage

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_LATEX_RE = re.compile(r"(\$\$[\s\S]+?\$\$|\$[^$\n]+\$|\\begin\{)")
_HEADING_RE = re.compile(r"^#{1,2}\s+(.+)$")

_MAX_CELLS = 1000
_MAX_OUTPUT_CHARS = 6000
_MAX_CELLS_PER_PAGE = 6
_MAX_CHARS_PER_PAGE = 4000
_SUPPORTED_IMG_MIMES = {
    "image/png": "png",
    "image/jpeg": "jpeg",
    "image/jpg": "jpeg",
    "image/webp": "webp",
}


def _as_text(value: Any) -> str:
    if isinstance(value, list):
        return "".join(str(item) for item in value)
    if value is None:
        return ""
    return str(value)


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def _truncate(text: str, limit: int = _MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\n... [output truncated]"


def _decode_b64_image(raw: Any) -> bytes | None:
    text = _as_text(raw).strip()
    if not text:
        return None
    try:
        return base64.b64decode(text, validate=False)
    except (binascii.Error, ValueError):
        return None


class IpynbParser:
    """Parses .ipynb JSON notebooks into logical ExtractedPage sections without code execution."""

    def __init__(self, *, max_cells: int = _MAX_CELLS) -> None:
        self.max_cells = max_cells

    def parse(
        self,
        file_path: Path,
        *,
        title: str | None = None,
        parse_images: bool = True,
        include_outputs: bool = True,
    ) -> ExtractedDocument:
        try:
            raw_json = json.loads(file_path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid .ipynb notebook JSON: {exc}") from exc

        if not isinstance(raw_json, dict):
            raise ValueError("Invalid .ipynb notebook: root must be a JSON object.")

        cells = raw_json.get("cells")
        if (
            cells is None
            and isinstance(raw_json.get("worksheets"), list)
            and raw_json["worksheets"]
        ):
            first_ws = raw_json["worksheets"][0]
            if isinstance(first_ws, dict):
                cells = first_ws.get("cells")

        if not isinstance(cells, list):
            raise ValueError("Invalid .ipynb notebook: missing 'cells' list.")
        if len(cells) > self.max_cells:
            raise ValueError(
                f"Notebook has {len(cells)} cells, exceeding limit of {self.max_cells}."
            )

        nb_meta = raw_json.get("metadata") if isinstance(raw_json.get("metadata"), dict) else {}
        lang = (
            (nb_meta.get("kernelspec") or {}).get("language")
            or (nb_meta.get("language_info") or {}).get("name")
            or "python"
        )
        lang = str(lang).strip().lower() or "python"
        doc_title = title or file_path.stem

        pages: list[ExtractedPage] = []
        buf_md: list[str] = []
        buf_raw: list[str] = []
        buf_assets: list[ExtractedAsset] = []
        buf_heading: str | None = None
        buf_has_eq = False
        buf_has_tbl = False
        buf_cell_count = 0
        buf_chars = 0

        def _flush_page() -> None:
            nonlocal buf_md, buf_raw, buf_assets, buf_heading, buf_has_eq, buf_has_tbl
            nonlocal buf_cell_count, buf_chars
            if not buf_md and not buf_assets:
                return
            page_num = len(pages) + 1
            first_img = buf_assets[0] if buf_assets else None
            pages.append(
                ExtractedPage(
                    page_number=page_num,
                    slide_title=buf_heading or f"Section {page_num}",
                    section_heading=buf_heading,
                    raw_text="\n\n".join(buf_raw).strip(),
                    clean_markdown="\n\n".join(buf_md).strip(),
                    rendered_image_bytes=first_img.image_bytes if first_img else None,
                    rendered_image_ext=first_img.image_ext if first_img else "webp",
                    has_visuals=bool(buf_assets),
                    has_tables=buf_has_tbl,
                    has_equations=buf_has_eq,
                    visual_complexity="high" if buf_assets else "low",
                    assets=buf_assets,
                    metadata_json={"source_format": "ipynb", "language": lang},
                )
            )
            buf_md = []
            buf_raw = []
            buf_assets = []
            buf_heading = None
            buf_has_eq = False
            buf_has_tbl = False
            buf_cell_count = 0
            buf_chars = 0

        for idx, cell in enumerate(cells, start=1):
            if not isinstance(cell, dict):
                continue
            cell_type = str(cell.get("cell_type") or "raw")
            source = _as_text(cell.get("source") if "source" in cell else cell.get("input")).strip()

            if cell_type == "markdown":
                if not source:
                    continue
                first_line = source.splitlines()[0].strip()
                heading_match = _HEADING_RE.match(first_line)
                if heading_match and buf_cell_count > 0:
                    _flush_page()
                if heading_match and buf_heading is None:
                    buf_heading = heading_match.group(1).strip()[:512]
                if _LATEX_RE.search(source):
                    buf_has_eq = True
                if "|" in source and "---" in source:
                    buf_has_tbl = True
                buf_md.append(source)
                buf_raw.append(source)
                buf_cell_count += 1
                buf_chars += len(source)
            elif cell_type == "code":
                exec_count = cell.get("execution_count")
                exec_label = f"In [{exec_count}]" if exec_count is not None else f"Cell {idx}"
                cell_parts: list[str] = []
                raw_parts: list[str] = []
                if source:
                    cell_parts.append(f"**{exec_label}**\n```{lang}\n{source}\n```")
                    raw_parts.append(source)

                if include_outputs:
                    outputs = cell.get("outputs") or []
                    if isinstance(outputs, list):
                        for out in outputs:
                            if not isinstance(out, dict):
                                continue
                            otype = str(out.get("output_type") or "")
                            if otype == "stream":
                                text = _truncate(_strip_ansi(_as_text(out.get("text"))).strip())
                                if text:
                                    cell_parts.append(f"Output:\n```text\n{text}\n```")
                                    raw_parts.append(text)
                            elif otype in {"execute_result", "display_data"}:
                                data = out.get("data") if isinstance(out.get("data"), dict) else {}
                                handled_text = False
                                if "text/markdown" in data:
                                    md_out = _truncate(_as_text(data["text/markdown"]).strip())
                                    if md_out:
                                        cell_parts.append(md_out)
                                        raw_parts.append(md_out)
                                        handled_text = True
                                elif "text/plain" in data:
                                    txt_out = _truncate(
                                        _strip_ansi(_as_text(data["text/plain"])).strip()
                                    )
                                    if txt_out:
                                        cell_parts.append(f"Output:\n```text\n{txt_out}\n```")
                                        raw_parts.append(txt_out)
                                        handled_text = True
                                if not handled_text and "text/html" in data:
                                    html_raw = _as_text(data["text/html"])
                                    stripped = _truncate(
                                        re.sub(r"\s+", " ", _HTML_TAG_RE.sub(" ", html_raw)).strip()
                                    )
                                    if stripped:
                                        cell_parts.append(f"Output: {stripped}")
                                        raw_parts.append(stripped)
                                if parse_images:
                                    for mime, img_ext in _SUPPORTED_IMG_MIMES.items():
                                        if mime in data:
                                            img_bytes = _decode_b64_image(data[mime])
                                            if img_bytes:
                                                buf_assets.append(
                                                    ExtractedAsset(
                                                        asset_index=len(buf_assets),
                                                        asset_type="plot",
                                                    title=f"{exec_label} output plot",
                                                    description=(
                                                        f"Notebook plot from {exec_label}"
                                                    ),
                                                        image_bytes=img_bytes,
                                                        image_ext=img_ext,
                                                    )
                                                )
                                                cell_parts.append(f"*[Plot from {exec_label}]*")
                                                break
                            elif otype == "error":
                                ename = str(out.get("ename") or "Error")
                                evalue = str(out.get("evalue") or "")
                                tb_lines = out.get("traceback") or []
                                tb = _truncate(
                                    _strip_ansi(_as_text("\n".join(map(str, tb_lines)))).strip(),
                                    2500,
                                )
                                err_msg = f"{ename}: {evalue}".strip()
                                cell_parts.append(
                                    f"Error:\n```text\n{tb or err_msg}\n```"
                                )
                                raw_parts.append(err_msg)

                if cell_parts:
                    joined = "\n\n".join(cell_parts)
                    buf_md.append(joined)
                    buf_raw.append("\n".join(raw_parts))
                    buf_cell_count += 1
                    buf_chars += len(joined)
            else:
                if source:
                    buf_md.append(source)
                    buf_raw.append(source)
                    buf_cell_count += 1
                    buf_chars += len(source)

            if buf_cell_count >= _MAX_CELLS_PER_PAGE or buf_chars >= _MAX_CHARS_PER_PAGE:
                _flush_page()

        _flush_page()
        if not pages:
            pages.append(
                ExtractedPage(
                    page_number=1,
                    slide_title=doc_title,
                    raw_text="",
                    clean_markdown="*Empty notebook.*",
                    metadata_json={"source_format": "ipynb", "language": lang},
                )
            )

        return ExtractedDocument(
            title=doc_title,
            source_mime_type="application/x-ipynb+json",
            pages=pages,
            metadata_json={"source_format": "ipynb", "language": lang, "cell_count": len(cells)},
        )
