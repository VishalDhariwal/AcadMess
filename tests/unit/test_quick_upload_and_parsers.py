"""Unit tests for IpynbParser, ImageParser, Quick Upload UI/API, and Quick MCP tools."""

import base64
import io
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PIL import Image as PILImage

from acadmess.auth.policy import AccessDeniedError
from acadmess.auth.scope import AccessScope
from acadmess.ingestion.image_parser import ImageParser
from acadmess.ingestion.ipynb_parser import IpynbParser
from acadmess.mcp.handlers import AcademicToolHandler
from acadmess.storage.local import LocalFilesystemStorage


def _make_png_bytes(color: tuple[int, int, int] = (37, 99, 235)) -> bytes:
    buf = io.BytesIO()
    PILImage.new("RGB", (32, 24), color=color).save(buf, format="PNG")
    return buf.getvalue()


def test_ipynb_parser_extracts_markdown_code_outputs_and_plots(tmp_path: Path) -> None:
    png_b64 = base64.b64encode(_make_png_bytes()).decode("ascii")
    nb = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {"kernelspec": {"language": "python"}},
        "cells": [
            {
                "cell_type": "markdown",
                "source": [
                    "# Linear Regression\n",
                    "Loss: $L = \\frac{1}{n}\\sum (y - \\hat{y})^2$",
                ],
            },
            {
                "cell_type": "code",
                "execution_count": 1,
                "source": ["import numpy as np\n", "print('ok')"],
                "outputs": [
                    {"output_type": "stream", "text": ["ok\n"]},
                    {
                        "output_type": "display_data",
                        "data": {"image/png": png_b64, "text/plain": "<Figure>"},
                    },
                    {
                        "output_type": "error",
                        "ename": "ValueError",
                        "evalue": "bad shape",
                        "traceback": ["\x1b[31mValueError: bad shape\x1b[0m"],
                    },
                ],
            },
        ],
    }
    nb_path = tmp_path / "lab1.ipynb"
    nb_path.write_text(json.dumps(nb), encoding="utf-8")

    parser = IpynbParser()
    doc = parser.parse(nb_path, parse_images=True, include_outputs=True)
    assert doc.source_mime_type == "application/x-ipynb+json"
    assert len(doc.pages) == 1
    page = doc.pages[0]
    assert page.slide_title == "Linear Regression"
    assert page.has_equations is True
    assert page.has_visuals is True
    assert len(page.assets) == 1
    assert page.assets[0].asset_type == "plot"
    assert "```python" in page.clean_markdown
    assert "ok" in page.clean_markdown
    assert "ValueError: bad shape" in page.clean_markdown
    assert "\x1b[" not in page.clean_markdown

    # Text-only + no-outputs modes
    doc_no_img = parser.parse(nb_path, parse_images=False, include_outputs=False)
    assert doc_no_img.pages[0].has_visuals is False
    assert doc_no_img.pages[0].assets == []
    assert "Output:" not in doc_no_img.pages[0].clean_markdown
    assert "ValueError: bad shape" not in doc_no_img.pages[0].clean_markdown


def test_ipynb_parser_rejects_invalid_json(tmp_path: Path) -> None:
    bad = tmp_path / "broken.ipynb"
    bad.write_text("{not-json", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid .ipynb"):
        IpynbParser().parse(bad)


def test_image_parser_validates_and_normalizes_to_webp(tmp_path: Path) -> None:
    img_path = tmp_path / "diagram.png"
    img_path.write_bytes(_make_png_bytes())

    doc = ImageParser().parse(img_path, title="Architecture Diagram")
    assert doc.source_mime_type == "image/png"
    assert len(doc.pages) == 1
    assert doc.pages[0].has_visuals is True
    assert doc.pages[0].rendered_image_ext == "webp"
    assert doc.pages[0].rendered_image_bytes is not None
    assert len(doc.pages[0].assets) == 1

    corrupt = tmp_path / "bad.png"
    corrupt.write_bytes(b"not-an-image")
    with pytest.raises(ValueError, match="Invalid or corrupted image"):
        ImageParser().parse(corrupt)


def test_quick_mcp_handlers_read_filter_and_image(tmp_path: Path) -> None:
    storage = LocalFilesystemStorage(tmp_path / "storage")
    doc_id = uuid.uuid4()
    ws_id = uuid.uuid4()
    img_key = f"workspaces/{ws_id}/quick/{doc_id}/pages/page_0001.webp"
    storage.save_bytes(img_key, _make_png_bytes())

    p1 = SimpleNamespace(
        page_number=1,
        label="Abstract",
        raw_text="Transformers use self-attention.",
        clean_markdown="Transformers use self-attention.",
        rendered_image_key=img_key,
    )
    p2 = SimpleNamespace(
        page_number=2,
        label="Experiments",
        raw_text="BLEU score improves on WMT14.",
        clean_markdown="BLEU score improves on WMT14.",
        rendered_image_key=None,
    )
    qdoc = SimpleNamespace(
        id=doc_id,
        workspace_id=ws_id,
        title="Attention Paper",
        source_filename="attention.pdf",
        file_ext=".pdf",
        total_pages=2,
        ingestion_status="ready",
        is_published=True,
        created_at=datetime.now(UTC),
        pages=[p1, p2],
    )

    sess = MagicMock()
    sess.__enter__.return_value = sess
    sess.scalars.return_value.all.return_value = [qdoc]
    sess.scalar.side_effect = [qdoc, qdoc, qdoc, p1, qdoc]

    handler = AcademicToolHandler(
        session_provider=lambda: sess,
        storage=storage,
        retrieval_service=MagicMock(),
    )
    scope = AccessScope(
        is_admin=True,
        workspace_ids=frozenset({ws_id}),
        include_unpublished=True,
    )

    listed = handler.list_quick_documents(scope=scope)
    assert len(listed["quick_documents"]) == 1
    assert listed["quick_documents"][0]["title"] == "Attention Paper"

    read_all = handler.read_quick_document(document_id=str(doc_id), scope=scope)
    assert len(read_all["pages"]) == 2

    read_filtered = handler.read_quick_document(
        document_id=str(doc_id), query="BLEU", scope=scope
    )
    assert [p["page_number"] for p in read_filtered["pages"]] == [2]

    meta, out_bytes, mime = handler.get_quick_document_image(
        document_id=str(doc_id), page_number=1, output_format="webp", scope=scope
    )
    assert mime == "image/webp"
    assert meta["title"] == "Attention Paper"
    assert len(out_bytes) > 0

    # Unpublished gating
    qdoc.is_published = False
    restricted = AccessScope(is_admin=False, workspace_id=ws_id, include_unpublished=False)
    with pytest.raises(AccessDeniedError):
        handler.read_quick_document(document_id=str(doc_id), scope=restricted)


def test_quick_upload_page_renders_editable_title_and_delete_button() -> None:
    import acadmess.api.ui.pages_quick as pq
    from acadmess.api.ui.data import PortalSnapshot
    from acadmess.api.ui.pages_quick import quick_upload_page

    orig_loader = pq.load_portal_snapshot
    pq.load_portal_snapshot = lambda _ctx: PortalSnapshot()
    try:
        qdoc = SimpleNamespace(
            id=uuid.uuid4(),
            title="My Research Paper",
            source_filename="paper.pdf",
            file_ext=".pdf",
            total_pages=8,
            ingestion_status="ready",
            is_published=True,
            created_at=datetime.now(UTC),
        )
        sess = MagicMock()
        sess.__enter__.return_value = sess
        sess.scalars.return_value.all.return_value = [qdoc]
        ctx = SimpleNamespace(
            container=SimpleNamespace(session_provider=lambda: sess),
            active_workspace_id=None,
            active_workspace=None,
            user=None,
            can_edit_courses=True,
            include_unpublished=True,
        )
        res = quick_upload_page(ctx, page=1, per_page=12)
        html_body = res.body.decode()
        assert res.status_code == 200
        assert "Quick Upload" in html_body
        assert "My Research Paper" in html_body
        assert "Rename" in html_body
        assert "Delete" in html_body
        assert "quick-title-input" in html_body
    finally:
        pq.load_portal_snapshot = orig_loader
