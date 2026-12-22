"""Regression coverage for HTML, script-data and browser DOM XSS boundaries."""

import json
import re
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer, PortalContext
from acadmess.api.ui.components import _nav_link, render_app_shell
from acadmess.api.ui.data import PortalSnapshot
from acadmess.api.ui.pages_portal import _render_materials_card
from acadmess.config import Settings

PAYLOADS = [
    "<script>alert(1)</script>",
    "<img src=x onerror=alert(1)>",
    "</script><img src=x onerror=alert(1)>",
]


def _application_json(markup: str, element_id: str) -> object:
    match = re.search(
        rf'<script type="application/json" id="{re.escape(element_id)}">(.*?)</script>',
        markup,
        flags=re.DOTALL,
    )
    assert match, f"missing application/json element {element_id}"
    return json.loads(match.group(1))


def test_sidebar_escapes_group_label_in_html_text_and_attribute_contexts() -> None:
    for payload in PAYLOADS:
        rendered = _nav_link("/ui/groups/example", "<svg></svg>", payload, "group", "")
        assert payload not in rendered
        assert "&lt;" in rendered
        assert 'href="/ui/groups/example"' in rendered


def test_portal_json_data_is_non_executable_and_script_context_safe() -> None:
    payload = PAYLOADS[-1]
    ctx = PortalContext(
        container=ApiContainer(
            settings=Settings(
                org_mode=False,
                dev_owner_mode=True,
                public_base_url="http://127.0.0.1:8080",
            )
        ),
        role="owner",
    )
    rendered = render_app_shell(
        ctx,
        title="Dashboard",
        active_nav="dashboard",
        body_html="<p>Dashboard</p>",
        units_map={"CS101": [{"title": payload}]},
        doc_versions=[{"label": payload}],
        default_uni=payload,
    )
    assert payload not in rendered
    assert "</script><img" not in rendered
    assert _application_json(rendered, "portal-ui-data") == {
        "units": {"CS101": [{"title": payload}]},
        "documents": [{"label": payload}],
    }
    assert "JSON.parse(document.getElementById('portal-ui-data')" in rendered
    assert f'value="{payload}"' not in rendered
    assert 'value="&lt;/script&gt;&lt;img src=x onerror=alert(1)&gt;"' in rendered


def test_materials_ssr_escapes_subject_document_filename_and_user_text() -> None:
    payload = PAYLOADS[1]
    doc = SimpleNamespace(
        id=uuid.uuid4(),
        title=payload,
        source_filename="notes</script><img src=x onerror=alert(1)>.pdf",
        doc_type="pdf",
        created_at=datetime.now(UTC),
        subject=SimpleNamespace(code="CS<script>alert(1)</script>", name=payload),
        is_published=False,
        version_number=1,
        uploaded_by_user_id=None,
    )
    ctx = SimpleNamespace(
        active_workspace=None,
        user=None,
        can_edit_courses=False,
        can_modify_document=lambda _doc: False,
    )
    rendered = _render_materials_card(ctx, PortalSnapshot(docs=[doc]))
    assert "<script>alert(1)</script>" not in rendered
    assert "<img src=x onerror=alert(1)>" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "&lt;img src=x onerror=alert(1)&gt;" in rendered
    assert "notes&lt;/script&gt;&lt;img" in rendered


def test_security_headers_are_present_on_app_responses() -> None:
    container = ApiContainer(
        settings=Settings(
            org_mode=False,
            dev_owner_mode=True,
            public_base_url="http://127.0.0.1:8080",
        )
    )
    with TestClient(create_app(container=container, mount_mcp=False)) as client:
        response = client.get("/healthz")
        landing = client.get("/")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "object-src 'none'" in response.headers["content-security-policy"]
    assert "default-src 'self'" in response.headers["content-security-policy-report-only"]
    assert "script-src 'self'" in response.headers["content-security-policy-report-only"]
    assert landing.status_code == 200
    assert landing.headers["content-security-policy"] == response.headers[
        "content-security-policy"
    ]
