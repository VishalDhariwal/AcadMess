"""Minimalist portal pages: Library (/app), Connect AI (/ui/connect), and Settings (/ui/settings)."""

# HTML and JavaScript templates are intentionally kept as readable markup.
# ruff: noqa: E501

from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select

from acadmess.api.deps import PortalContext, PortalUiDep
from acadmess.api.ui.components import (
    esc,
    fmt_date,
    render_app_shell,
    subject_color_class,
)
from acadmess.api.ui.data import (
    PortalSnapshot,
    doc_processing_label,
    doc_version_num,
    is_doc_published,
    load_portal_snapshot,
)
from acadmess.api.ui.icons import (
    file_ext_badge,
    icon_book,
    icon_check,
    icon_dots,
    icon_file,
    icon_layers,
    icon_plus,
    icon_upload,
)
from acadmess.api.ui.security import json_for_html_script
from acadmess.db.models import OAuthClient, OAuthToken
from acadmess.local_mode import issue_local_mcp_pairing_code
from acadmess.local_tunnel import (
    get_active_tunnel_url,
    load_saved_ngrok_token,
    save_ngrok_token,
    start_ngrok_tunnel,
)

router = APIRouter(tags=["portal-ui"])


class LocalNgrokConnectIn(BaseModel):
    authtoken: str


@router.post("/api/local/ngrok/connect")
def local_ngrok_connect(
    payload: LocalNgrokConnectIn, request: Request, ctx: PortalUiDep
) -> dict[str, str]:
    """Verify an ngrok authtoken, open the HTTPS tunnel, and persist it locally."""
    from acadmess.api.app import register_allowed_mcp_host

    cfg = ctx.container.settings
    if cfg.deployment_mode != "local":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    try:
        tunnel_url = start_ngrok_tunnel(payload.authtoken)
        save_ngrok_token(cfg, payload.authtoken)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    cfg.public_base_url = tunnel_url
    register_allowed_mcp_host(
        getattr(request.app.state, "mcp_transport_security", None), tunnel_url
    )
    return {
        "status": "connected",
        "public_base_url": tunnel_url,
        "mcp_url": f"{tunnel_url}/mcp/",
    }


_GUIDE_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_ALLOWED_GUIDE_IMAGES = frozenset({
    "guide-chatgpt-add-mcp.webp",
    "guide-chatgpt-continue.webp",
    "guide-acadmess-authorize.webp",
})


@router.get("/ui/assets/guide/{filename}")
def portal_guide_asset(filename: str) -> Response:
    """Serve static ChatGPT setup guide screenshots from an explicit allowlist."""
    if filename not in _ALLOWED_GUIDE_IMAGES:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guide asset not found.")
    asset_path = _GUIDE_ASSETS_DIR / filename
    if not asset_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guide asset not found.")
    return Response(
        content=asset_path.read_bytes(),
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=86400"},
    )


def _render_page(
    ctx: PortalContext,
    snap: PortalSnapshot,
    *,
    title: str,
    active_nav: str,
    body_html: str,
    search_query: str = "",
    extra_script: str = "",
) -> HTMLResponse:
    html_doc = render_app_shell(
        ctx,
        title=title,
        active_nav=active_nav,
        body_html=body_html,
        quota=snap.quota,
        units_map=snap.units_map,
        doc_versions=snap.doc_versions,
        subject_options_html=snap.subject_options_html,
        default_uni=snap.default_uni,
        uni_readonly=snap.uni_readonly,
        search_query=search_query,
        extra_script=extra_script,
    )
    return HTMLResponse(content=html_doc)


def _render_subject_cards(
    ctx: PortalContext, snap: PortalSnapshot, *, limit: int | None = None
) -> str:
    items = snap.subjects[:limit] if limit is not None else snap.subjects
    if not items:
        add_btn = (
            '<button type="button" class="btn btn-primary" '
            'onclick="openModal(\'subject-modal\')">+ New Subject</button>'
            if ctx.can_create_subject
            else ""
        )
        return (
            '<div class="card card-pad" style="text-align:center;padding:34px 20px;">'
            '<div style="font-weight:700;margin-bottom:4px;">No subjects yet</div>'
            '<div style="color:var(--muted);font-size:0.88rem;margin-bottom:14px;">'
            "Create your first subject to organize lecture slides, PDFs, and notes."
            "</div>"
            f"{add_btn}</div>"
        )

    cards: list[str] = []
    for idx, s in enumerate(items):
        s_docs = snap.docs_by_subj.get(s.id, [])
        course_publish_controls = ""
        if (
            ctx.can_edit_courses
            and ctx.active_workspace is not None
            and ctx.active_workspace.kind == "personal"
        ):
            latest_by_group = {}
            for doc in s_docs:
                if not ctx.can_modify_document(doc):
                    continue
                version_group = getattr(doc, "version_group_id", None) or doc.id
                previous = latest_by_group.get(version_group)
                if previous is None or getattr(doc, "version_number", 1) > getattr(
                    previous, "version_number", 1
                ):
                    latest_by_group[version_group] = doc
            latest_docs = list(latest_by_group.values())
            all_mod_docs = [doc for doc in s_docs if ctx.can_modify_document(doc)]
            if latest_docs:
                published_count = sum(1 for doc in all_mod_docs if is_doc_published(doc))
                publish_target = published_count == 0
                target_docs = latest_docs if publish_target else all_mod_docs
                document_ids = esc(json_for_html_script([str(doc.id) for doc in target_docs]))
                action_label = (
                    "Publish to AI" if publish_target else "Unpublish"
                )
                course_publish_controls = f"""
  <div class="subj-publish-control">
    <span>{published_count}/{len(all_mod_docs)} published</span>
    <button type="button" class="text-action" data-document-ids="{document_ids}"
      data-publish-target="{'true' if publish_target else 'false'}"
      onclick="toggleSubjectPublished(this)">{action_label}</button>
    <span class="status-msg" role="status" aria-live="polite"></span>
  </div>"""
        doc_word = "document" if len(s_docs) == 1 else "documents"
        blob = f"{s.code} {s.name} {s.term or ''}".lower()
        cards.append(
            f"""
<div class="subject-card search-item" data-search="{esc(blob)}">
  <div class="subj-top">
    <div class="stat-ico {subject_color_class(idx)}">{icon_book(19)}</div>
    <div style="min-width:0;">
      <h3 class="subj-title">{esc(s.code)} &mdash; {esc(s.name)}</h3>
      <div class="subj-meta">
        {len(s_docs)} {doc_word}
      </div>
    </div>
  </div>
  <div class="subj-foot">
    <span style="font-size:0.78rem;color:var(--muted);">{esc(s.term or '')}</span>
    <a class="btn btn-outline btn-sm" href="/ui/subjects/{s.id}">Open &rarr;</a>
  </div>
  {course_publish_controls}
</div>"""
        )
    return f'<div class="subject-grid">{"".join(cards)}</div>'


def _build_page_href(
    base_url: str,
    *,
    page: int,
    per_page: int,
    q: str,
    doc_filter: str,
    status_filter: str,
    subject_filter: str = "",
) -> str:
    params: dict[str, str | int] = {"page": page, "per_page": per_page}
    if q:
        params["q"] = q
    if doc_filter and doc_filter != "all":
        params["doc_filter"] = doc_filter
    if status_filter:
        params["status_filter"] = status_filter
    if subject_filter:
        params["subject_filter"] = subject_filter
    return f"{base_url}?{urlencode(params)}#materials"


def _render_materials_card(
    ctx: PortalContext,
    snap: PortalSnapshot,
    *,
    title: str = "Materials",
    limit: int | None = None,
    page: int = 1,
    per_page: int | None = None,
    q: str = "",
    doc_filter: str = "all",
    status_filter: str = "",
    subject_filter: str = "",
    base_url: str = "/app",
    show_status_filter: bool = False,
    show_subject_filter: bool = False,
) -> str:
    filtered_docs = list(snap.docs)
    if subject_filter:
        subj_norm = subject_filter.strip().upper()
        filtered_docs = [
            d for d in filtered_docs if d.subject.code.upper() == subj_norm
        ]
    q_norm = q.strip().lower()
    if q_norm:
        filtered_docs = [
            d
            for d in filtered_docs
            if q_norm
            in f"{d.title} {d.source_filename} {d.subject.code} {d.subject.name} {d.doc_type}".lower()
        ]
    if doc_filter == "slides":
        filtered_docs = [
            d
            for d in filtered_docs
            if d.doc_type.lower() == "slides" or d.source_filename.lower().endswith(".pptx")
        ]
    elif doc_filter == "pdf":
        filtered_docs = [
            d for d in filtered_docs if d.source_filename.lower().endswith(".pdf")
        ]
    elif doc_filter == "docx":
        filtered_docs = [
            d for d in filtered_docs if d.source_filename.lower().endswith(".docx")
        ]
    if status_filter == "published":
        filtered_docs = [d for d in filtered_docs if is_doc_published(d)]
    elif status_filter == "draft":
        filtered_docs = [d for d in filtered_docs if not is_doc_published(d)]

    total_docs = len(filtered_docs)
    pagination_html = ""
    if per_page is not None and per_page > 0:
        total_pages = max(1, (total_docs + per_page - 1) // per_page)
        current_page = min(max(1, page), total_pages)
        start_idx = (current_page - 1) * per_page
        end_idx = min(start_idx + per_page, total_docs)
        docs_to_render = filtered_docs[start_idx:end_idx]

        if total_docs > 0:
            showing_text = f"Showing {start_idx + 1}&ndash;{end_idx} of {total_docs}"
        else:
            showing_text = "0 materials"

        if total_pages > 1:
            prev_cls = "page-btn disabled" if current_page <= 1 else "page-btn"
            next_cls = "page-btn disabled" if current_page >= total_pages else "page-btn"
            prev_href = _build_page_href(
                base_url,
                page=max(1, current_page - 1),
                per_page=per_page,
                q=q,
                doc_filter=doc_filter,
                status_filter=status_filter,
                subject_filter=subject_filter,
            )
            next_href = _build_page_href(
                base_url,
                page=min(total_pages, current_page + 1),
                per_page=per_page,
                q=q,
                doc_filter=doc_filter,
                status_filter=status_filter,
                subject_filter=subject_filter,
            )
            start_p = max(1, current_page - 2)
            end_p = min(total_pages, start_p + 4)
            start_p = max(1, end_p - 4)
            page_nums = "".join(
                f'<a class="page-btn{" active" if p == current_page else ""}" '
                f'href="{esc(_build_page_href(base_url, page=p, per_page=per_page, q=q, doc_filter=doc_filter, status_filter=status_filter, subject_filter=subject_filter))}">{p}</a>'
                for p in range(start_p, end_p + 1)
            )
            controls = (
                f'<div class="pagination-controls">'
                f'<a class="{prev_cls}" href="{esc(prev_href)}">&larr; Prev</a>'
                f"{page_nums}"
                f'<a class="{next_cls}" href="{esc(next_href)}">Next &rarr;</a>'
                f"</div>"
            )
        else:
            controls = ""

        pagination_html = (
            f'<div class="pagination-bar">'
            f'<span class="pagination-meta">{showing_text}</span>'
            f"{controls}</div>"
        )
    else:
        docs_to_render = filtered_docs[:limit] if limit is not None else filtered_docs

    rows: list[str] = []
    for doc in docs_to_render:
        pub = is_doc_published(doc)
        ver = doc_version_num(doc)
        ext = doc.source_filename.rsplit(".", 1)[-1].lower() if "." in doc.source_filename else ""
        processing_label = doc_processing_label(doc)
        if processing_label is not None:
            status_pill = f'<span class="badge type">{processing_label}</span>'
        elif pub:
            status_pill = f'<span class="badge pub">{icon_check(11)} Published</span>'
        else:
            status_pill = '<span class="badge draft">Draft</span>'

        if ctx.can_edit_courses:
            can_mod = ctx.can_modify_document(doc)
            name_html = (
                f'<a href="/ui/documents/{doc.id}" style="font-weight:600;">{esc(doc.title)}</a>'
                f'<div style="font-size:0.76rem;color:var(--muted);">'
                f"{esc(doc.source_filename)}</div>"
            )
            pub_lbl = "Unpublish" if pub else "Publish"
            next_pub = "false" if pub else "true"
            mod_actions = (
                f'<button type="button" class="popover-item" '
                f'onclick="toggleDocPublish(\'{doc.id}\', {next_pub})">{pub_lbl}</button>'
                f'<button type="button" class="popover-item" '
                f'data-subject-code="{esc(doc.subject.code)}" '
                f'data-university="{esc(doc.subject.university)}" '
                f'data-parent-doc-id="{doc.id}" '
                f'onclick="openUploadModalFromEl(this)">Upload New Version</button>'
                f'<button type="button" class="popover-item danger" '
                f'data-doc-id="{doc.id}" '
                f'data-doc-title="{esc(doc.title)}" '
                f'onclick="deleteDocFromEl(this)">Delete</button>'
                if can_mod
                else '<div class="popover-item" style="color:var(--muted);cursor:default;">'
                "Owner/Uploader only</div>"
            )
            action_html = f"""
<div class="row-menu-wrap">
  <button type="button" class="icon-btn" onclick="toggleRowMenu(this)"
    aria-label="Material actions">{icon_dots()}</button>
  <div class="row-menu-pop">
    <a class="popover-item" href="/ui/documents/{doc.id}">Inspect Slides</a>{mod_actions}
  </div>
</div>"""
        else:
            name_html = (
                f'<span style="font-weight:600;">{esc(doc.title)}</span>'
                f'<div style="font-size:0.76rem;color:var(--muted);">'
                f"{esc(doc.source_filename)}</div>"
            )
            action_html = '<span class="badge">Read-only</span>'

        blob = (
            f"{doc.title} {doc.source_filename} {doc.subject.code} "
            f"{doc.subject.name} {doc.doc_type}"
        ).lower()
        rows.append(
            f"""
<tr class="mat-row search-item" data-doc-type="{esc(doc.doc_type.lower())}"
    data-ext="{ext}" data-status="{'published' if pub else 'draft'}"
    data-subject="{esc(doc.subject.code.upper())}" data-search="{esc(blob)}">
  <td>
    <div style="display:flex;align-items:center;gap:10px;">
      {file_ext_badge(doc.source_filename)}
      <div>{name_html}</div>
    </div>
  </td>
  <td>{esc(doc.subject.name)} ({esc(doc.subject.code)})</td>
  <td><span class="badge type">{esc(doc.doc_type.title())}</span></td>
  <td><span class="badge ver">v{ver}</span></td>
  <td>{status_pill}</td>
  <td style="color:var(--muted);font-size:0.83rem;">{esc(fmt_date(doc.created_at))}</td>
  <td style="text-align:right;">{action_html}</td>
</tr>"""
        )

    tbody = "".join(rows) if rows else (
        "<tr><td colspan='7' style='text-align:center;color:var(--muted);padding:26px;'>"
        "No materials match this filter.</td></tr>"
    )
    status_sel = (
        '<select id="mat-status-filter" class="form-select" '
        'style="width:auto;padding:5px 12px;font-size:0.82rem;border-radius:999px;">'
        f'<option value=""{" selected" if not status_filter else ""}>All Statuses</option>'
        f'<option value="published"{" selected" if status_filter == "published" else ""}>Published</option>'
        f'<option value="draft"{" selected" if status_filter == "draft" else ""}>Draft</option>'
        "</select>"
        if show_status_filter
        else ""
    )

    pills = [
        ("all", "All"),
        ("slides", "Slides"),
        ("pdf", "PDFs"),
        ("docx", "Docs"),
    ]
    pills_html = "".join(
        f'<button type="button" class="seg-pill{" active" if doc_filter == key else ""}" '
        f'data-mat-filter="{key}">{label}</button>'
        for key, label in pills
    )

    subject_sel = ""
    if show_subject_filter and snap.subjects:
        subj_opts = "".join(
            f'<option value="{esc(s.code)}"'
            f'{" selected" if subject_filter.strip().upper() == s.code.upper() else ""}>'
            f"{esc(s.code)} &mdash; {esc(s.name)}</option>"
            for s in snap.subjects
        )
        subject_sel = (
            '<select id="mat-subject-filter" class="form-select" '
            'style="width:auto;max-width:210px;padding:5px 12px;font-size:0.82rem;border-radius:999px;">'
            '<option value="">All Subjects</option>'
            f"{subj_opts}</select>"
        )

    server_paged_attr = ' data-server-paged="1"' if per_page is not None else ""
    return f"""
<div id="materials" class="section-hdr">
  <h2 class="section-title">{esc(title)}</h2>
  <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
    <div class="seg-pills" id="mat-type-pills"{server_paged_attr}>
      {pills_html}
    </div>
    {subject_sel}
    {status_sel}
    <input id="mat-inline-search" class="inline-search" style="padding-left:14px;"
      type="search" value="{esc(q)}" placeholder="Filter materials..." />
  </div>
</div>
<div class="card card-pad" style="padding:0;overflow:hidden;">
  <div style="overflow-x:auto;">
    <table class="data-table">
      <thead>
        <tr>
          <th>Name</th><th>Subject</th><th>Type</th><th>Version</th>
          <th>Status</th><th>Uploaded</th><th style="text-align:right;"></th>
        </tr>
      </thead>
      <tbody>{tbody}</tbody>
    </table>
  </div>
  <div style="padding:0 16px 14px;">{pagination_html}</div>
</div>"""


_MATERIALS_FILTER_JS = """
let activeMatFilter = document.querySelector('#mat-type-pills .seg-pill.active')?.dataset.matFilter || 'all';
const isServerPaged = Boolean(document.getElementById('mat-type-pills')?.dataset.serverPaged);

async function toggleSubjectPublished(button) {
  const docIds = JSON.parse(button.dataset.documentIds || '[]');
  const target = button.dataset.publishTarget === 'true';
  const status = button.parentElement.querySelector('.status-msg');
  if (!docIds.length) return;
  button.disabled = true;
  if (status) { status.classList.remove('err'); status.textContent = 'Updating...'; }
  try {
    for (const id of docIds) {
      const response = await fetch('/api/documents/' + encodeURIComponent(id), {
        method: 'PATCH',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({is_published: target})
      });
      if (!response.ok) throw new Error(await response.text());
    }
    location.reload();
  } catch (error) {
    button.disabled = false;
    if (status) { status.classList.add('err'); status.textContent = 'Could not update every material.'; }
  }
}

function navigateMaterialFilters() {
  const params = new URLSearchParams(window.location.search);
  params.set('page', '1');
  const q = (document.getElementById('mat-inline-search')?.value || '').trim();
  const st = document.getElementById('mat-status-filter')?.value || '';
  const subj = document.getElementById('mat-subject-filter')?.value || '';
  if (q) params.set('q', q); else params.delete('q');
  if (activeMatFilter && activeMatFilter !== 'all') params.set('doc_filter', activeMatFilter);
  else params.delete('doc_filter');
  if (st) params.set('status_filter', st); else params.delete('status_filter');
  if (subj) params.set('subject_filter', subj); else params.delete('subject_filter');
  window.location.href = '/app?' + params.toString() + '#materials';
}

function applyMaterialFilters() {
  if (isServerPaged) {
    navigateMaterialFilters();
    return;
  }
  const inlineQ = (document.getElementById('mat-inline-search')?.value || '').trim().toLowerCase();
  const topQ = (document.getElementById('global-search-input')?.value || '').trim().toLowerCase();
  const q = inlineQ || topQ;
  const st = document.getElementById('mat-status-filter')?.value || '';
  const subj = (document.getElementById('mat-subject-filter')?.value || '').trim().toUpperCase();
  document.querySelectorAll('tr.mat-row').forEach(tr => {
    const matchQ = !q || (tr.dataset.search || '').includes(q);
    const f = activeMatFilter;
    const matchType =
      f === 'all' ||
      (f === 'slides' && (tr.dataset.docType === 'slides' || tr.dataset.ext === 'pptx')) ||
      (f === 'pdf' && tr.dataset.ext === 'pdf') ||
      (f === 'docx' && tr.dataset.ext === 'docx');
    const matchSt = !st || tr.dataset.status === st;
    const matchSubj = !subj || (tr.dataset.subject || '') === subj;
    tr.style.display = (matchQ && matchType && matchSt && matchSubj) ? '' : 'none';
  });
}

document.querySelectorAll('#mat-type-pills .seg-pill').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#mat-type-pills .seg-pill').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    activeMatFilter = btn.dataset.matFilter || 'all';
    applyMaterialFilters();
  });
});

const matInlineSearch = document.getElementById('mat-inline-search');
if (matInlineSearch) {
  if (isServerPaged) {
    let _searchTimer = null;
    matInlineSearch.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); navigateMaterialFilters(); }
    });
    matInlineSearch.addEventListener('input', () => {
      window.clearTimeout(_searchTimer);
      _searchTimer = window.setTimeout(navigateMaterialFilters, 450);
    });
  } else {
    matInlineSearch.addEventListener('input', applyMaterialFilters);
  }
}
document.getElementById('mat-status-filter')?.addEventListener('change', applyMaterialFilters);
document.getElementById('mat-subject-filter')?.addEventListener('change', applyMaterialFilters);
"""


@router.get("/app", response_class=HTMLResponse)
def portal_dashboard(
    ctx: PortalUiDep,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=12, ge=5, le=50),
    q: str = Query(default=""),
    doc_filter: str = Query(default="all"),
    status_filter: str = Query(default=""),
    subject_filter: str = Query(default=""),
) -> HTMLResponse:
    snap = load_portal_snapshot(ctx)
    total_pages_indexed = sum(d.total_pages for d in snap.docs)
    published_docs = sum(1 for d in snap.docs if is_doc_published(d))

    new_subj_btn = (
        f'<button type="button" class="btn btn-outline" onclick="openModal(\'subject-modal\')">'
        f"{icon_plus(15)}<span>New Subject</span></button>"
        if ctx.can_create_subject
        else ""
    )
    upload_btn = (
        f'<button type="button" class="btn btn-primary" onclick="openUploadModal()">'
        f"{icon_upload(15)}<span>Upload</span></button>"
        if ctx.can_edit_courses
        else ""
    )

    subj_label = "Subject" if len(snap.subjects) == 1 else "Subjects"
    doc_label = "Document" if len(snap.docs) == 1 else "Documents"

    body_html = f"""
<div class="hero-row">
  <div>
    <h1 class="hero-title">Library</h1>
  </div>
  <div class="cta-row">{new_subj_btn}{upload_btn}</div>
</div>

<div class="stat-grid">
  <div class="stat-card">
    <div class="stat-ico ico-blue">{icon_book(19)}</div>
    <div>
      <div class="stat-card-value">{len(snap.subjects)}</div>
      <div class="stat-card-label">{subj_label}</div>
    </div>
  </div>
  <div class="stat-card">
    <div class="stat-ico ico-purple">{icon_file(19)}</div>
    <div>
      <div class="stat-card-value">{len(snap.docs)}</div>
      <div class="stat-card-label">{doc_label}</div>
    </div>
  </div>
  <div class="stat-card">
    <div class="stat-ico ico-emerald">{icon_check(19)}</div>
    <div>
      <div class="stat-card-value">{published_docs}</div>
      <div class="stat-card-label">Published</div>
    </div>
  </div>
  <div class="stat-card">
    <div class="stat-ico ico-amber">{icon_layers(19)}</div>
    <div>
      <div class="stat-card-value">{total_pages_indexed:,}</div>
      <div class="stat-card-label">Pages Indexed</div>
    </div>
  </div>
</div>

<div class="section-hdr">
  <h2 class="section-title">Subjects</h2>
</div>
{_render_subject_cards(ctx, snap)}

{_render_materials_card(
    ctx,
    snap,
    title="Materials",
    page=page,
    per_page=per_page,
    q=q,
    doc_filter=doc_filter,
    status_filter=status_filter,
    subject_filter=subject_filter,
    base_url="/app",
    show_status_filter=ctx.include_unpublished,
    show_subject_filter=True,
)}
"""
    return _render_page(
        ctx,
        snap,
        title="Library",
        active_nav="library",
        body_html=body_html,
        search_query=q,
        extra_script=_MATERIALS_FILTER_JS,
    )


@router.get("/ui/subjects", response_class=RedirectResponse)
def portal_subjects_redirect() -> RedirectResponse:
    return RedirectResponse(url="/app", status_code=status.HTTP_302_FOUND)


@router.get("/ui/materials", response_class=RedirectResponse)
def portal_materials_redirect(q: str = Query(default="")) -> RedirectResponse:
    url = "/app"
    if q.strip():
        url = f"/app?{urlencode({'q': q.strip()})}#materials"
    else:
        url = "/app#materials"
    return RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)


@router.get("/ui/connect", response_class=HTMLResponse)
def portal_connect_page(request: Request, ctx: PortalUiDep) -> HTMLResponse:
    snap = load_portal_snapshot(ctx)
    cfg = ctx.container.settings
    base_url = (
        get_active_tunnel_url()
        or (cfg.public_base_url or "").strip().rstrip("/")
        or str(request.base_url).rstrip("/")
    )
    mcp_url = f"{base_url}/mcp/"
    has_saved_ngrok_token = bool(load_saved_ngrok_token(cfg))

    pairing_code = (
        issue_local_mcp_pairing_code(
            request.app,
            ctx.user.id,
            ctx.active_workspace_id,
        )
        if ctx.user is not None and ctx.active_workspace_id is not None
        else "UNAVAILABLE"
    )
    ttl_minutes = 10

    active_tokens: list[OAuthToken] = []
    oauth_clients: list[OAuthClient] = []
    with ctx.container.session_provider() as session:
        token_stmt = select(OAuthToken).where(OAuthToken.revoked.is_(False))
        if ctx.user is not None:
            token_stmt = token_stmt.where(OAuthToken.user_id == ctx.user.id)
        active_tokens = list(session.scalars(token_stmt).all())
        client_ids = {token.client_id for token in active_tokens}
        if client_ids:
            oauth_clients = list(
                session.scalars(
                    select(OAuthClient).where(OAuthClient.client_id.in_(client_ids))
                ).all()
            )

    tokens_by_client: dict[str, list[OAuthToken]] = {}
    for token in active_tokens:
        tokens_by_client.setdefault(token.client_id, []).append(token)
    client_by_id = {client.client_id: client for client in oauth_clients}
    connection_rows: list[dict[str, str]] = []
    for client_id in tokens_by_client:
        client = client_by_id.get(client_id)
        client_info = client.client_info_json if client else {}
        connection_rows.append(
            {
                "client_id": client_id,
                "name": str(client_info.get("client_name") or "External AI assistant"),
            }
        )

    def _render_connections(provider: str) -> str:
        provider_clients = [
            connection
            for connection in connection_rows
            if provider in connection["name"].lower()
        ]
        if not provider_clients:
            return (
                '<div class="connect-status connect-status-idle">'
                '<span class="connect-status-dot"></span>Not connected yet</div>'
            )
        rows = "".join(
            '<div class="connect-authorization-row">'
            '<div class="connect-auth-main">'
            '<span class="connect-status connect-status-active">'
            '<span class="connect-status-dot"></span>Connected</span>'
            f'<strong>{esc(c["name"])}</strong>'
            "</div>"
            f'<button type="button" class="btn btn-outline btn-sm connect-revoke" '
            f'data-client-id="{esc(c["client_id"])}">Disconnect</button>'
            "</div>"
            for c in provider_clients
        )
        return f'<div class="connect-auth-list">{rows}</div>'

    ngrok_badge = (
        '<span class="connect-status connect-status-active" id="local-ngrok-badge">Connected</span>'
        if has_saved_ngrok_token or base_url.startswith("https://")
        else '<span class="connect-status connect-status-idle" id="local-ngrok-badge" hidden>Not connected</span>'
    )

    body_html = f"""
<div class="connect-page">
  <div class="connect-page-header">
    <h1 class="hero-title">Connect AI</h1>
  </div>

  <div class="connect-tabs" role="tablist" aria-label="Connection and Setup Guide">
    <button type="button" class="connect-tab is-active" role="tab" aria-selected="true"
      data-connect-tab="connection">Connection</button>
    <button type="button" class="connect-tab" role="tab" aria-selected="false"
      data-connect-tab="guide">ChatGPT Setup Guide</button>
    <button type="button" class="connect-tab" role="tab" aria-selected="false"
      data-connect-tab="claude">Claude Desktop</button>
  </div>

  <div class="connect-tab-panel" data-connect-panel="connection">
    <div class="card connect-url-card">
      <div class="connect-url-heading">
        <div>
          <h2>MCP Server URL</h2>
          <p>Paste this URL when adding Acadmess as a custom connector in ChatGPT or Claude.</p>
        </div>
        <span class="connect-url-secure">OAuth 2.1 + PKCE</span>
      </div>
      <div class="connect-url-control">
        <code id="local-mcp-url">{esc(mcp_url)}</code>
        <button type="button" class="btn btn-primary btn-sm local-copy-button"
          data-copy-target="local-mcp-url" data-copy-status="local-mcp-copy-status"
          data-copy-label="Copy URL">Copy URL</button>
        <span id="local-mcp-copy-status" class="connect-copy-status" role="status" aria-live="polite"></span>
      </div>

      <div style="margin-top:16px;padding-top:14px;border-top:1px solid var(--border);">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px;">
          <span style="font-size:0.84rem;font-weight:700;">Public HTTPS Tunnel (ngrok)</span>
          <div style="display:flex;align-items:center;gap:10px;">
            <a href="https://dashboard.ngrok.com/get-started/your-authtoken" target="_blank" rel="noopener noreferrer"
              class="text-action" style="font-size:0.8rem;">Get ngrok token &nearr;</a>
            {ngrok_badge}
          </div>
        </div>
        <form id="local-ngrok-form" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <input type="password" id="local-ngrok-token" class="form-input" style="flex:1;min-width:220px;"
            placeholder="{'Saved in local settings (paste new token to update)' if has_saved_ngrok_token else 'Paste your ngrok authtoken...'}"
            autocomplete="off" />
          <button type="submit" id="local-ngrok-connect-btn" class="btn btn-outline btn-sm">
            {'Reconnect ngrok' if has_saved_ngrok_token else 'Connect ngrok'}
          </button>
        </form>
        <div id="local-ngrok-status" class="connect-copy-status" style="margin-top:6px;" role="status" aria-live="polite"></div>
      </div>
    </div>

    <div class="card connect-url-card">
      <div class="connect-url-heading">
        <div>
          <h2>One-Time Pairing Code</h2>
          <p>Enter this code on the Acadmess authorization prompt during setup.</p>
        </div>
      </div>
      <div class="local-pair-code">
        <div class="local-pair-code-main">
          <span class="local-pair-code-label">Pairing Code</span>
          <code id="local-pairing-code">{esc(pairing_code)}</code>
          <span class="local-pair-code-expiry">Expires in {ttl_minutes} minutes</span>
        </div>
        <div class="local-pair-code-actions">
          <button type="button" class="btn btn-primary btn-sm local-copy-button"
            data-copy-target="local-pairing-code" data-copy-status="local-pairing-copy-status"
            data-copy-label="Copy Code">Copy Code</button>
          <button type="button" class="btn btn-outline btn-sm" onclick="location.reload()">Refresh</button>
          <span id="local-pairing-copy-status" class="connect-copy-status" role="status" aria-live="polite"></span>
        </div>
      </div>
    </div>

    <div class="connect-provider-grid">
      <div class="card connect-provider-card">
        <div class="connect-provider-heading">
          <span class="connect-provider-icon connect-chatgpt-icon">G</span>
          <div>
            <h2>ChatGPT</h2>
            <p>Web &amp; Desktop MCP Connector</p>
          </div>
        </div>
        {_render_connections("chatgpt")}
      </div>
      <div class="card connect-provider-card">
        <div class="connect-provider-heading">
          <span class="connect-provider-icon connect-claude-icon">C</span>
          <div>
            <h2>Claude</h2>
            <p>Claude Desktop &amp; Custom Integrations</p>
          </div>
        </div>
        {_render_connections("claude")}
      </div>
    </div>

    <details class="card connect-troubleshooting">
      <summary>
        <div>
          <strong>Troubleshooting</strong>
          <small>Quick fixes if ChatGPT or Claude fails to confirm the connection</small>
        </div>
      </summary>
      <ul>
        <li>If you see <em>“We couldn&apos;t confirm the connection”</em>, restart Acadmess or reconnect ngrok so the public HTTPS host matches your active tunnel.</li>
        <li>Pairing codes expire after {ttl_minutes} minutes and work once — click <strong>Refresh</strong> above to generate a fresh code.</li>
        <li>Only <strong>Published</strong> documents are searchable by AI assistants. Drafts stay private until published.</li>
      </ul>
    </details>
  </div>

  <div class="connect-tab-panel" data-connect-panel="guide" hidden>
    <div class="card connect-guide-card">
      <h2>ChatGPT Setup Guide</h2>
      <p class="connect-guide-intro">Follow these 4 quick steps. Click any screenshot to zoom in.</p>

      <div class="connect-guide-steps">
        <div class="connect-guide-step">
          <div class="connect-guide-num">1</div>
          <div>
            <h3>Open ChatGPT Apps &amp; Create Connector</h3>
            <p>In ChatGPT, open <strong>Settings &rarr; Apps &amp; Connectors</strong> (with Developer Mode enabled) and click <strong>Create</strong>.</p>
          </div>
        </div>

        <div class="connect-guide-step">
          <div class="connect-guide-num">2</div>
          <div>
            <h3>Paste your MCP Server URL</h3>
            <p>Name the connector <strong>Acadmess</strong>, set Authentication to <strong>OAuth</strong>, and paste your live MCP URL:</p>
            <div class="guide-inline-chip">
              <code id="local-guide-mcp-url">{esc(mcp_url)}</code>
              <button type="button" class="btn btn-outline btn-sm local-copy-button"
                data-copy-target="local-guide-mcp-url" data-copy-status="guide-url-copy-status"
                data-copy-label="Copy">Copy</button>
              <span id="guide-url-copy-status" class="connect-copy-status" role="status" aria-live="polite"></span>
            </div>
            <img class="connect-guide-shot" src="/ui/assets/guide/guide-chatgpt-add-mcp.webp"
              alt="ChatGPT Add MCP connector form" onclick="openGuideLightbox(this.src, this.alt)" />
          </div>
        </div>

        <div class="connect-guide-step">
          <div class="connect-guide-num">3</div>
          <div>
            <h3>Click Continue to Authorize</h3>
            <p>ChatGPT will open a confirmation prompt before redirecting to your local Acadmess authorization screen.</p>
            <img class="connect-guide-shot" src="/ui/assets/guide/guide-chatgpt-continue.webp"
              alt="ChatGPT continue to authorize prompt" onclick="openGuideLightbox(this.src, this.alt)" />
          </div>
        </div>

        <div class="connect-guide-step">
          <div class="connect-guide-num">4</div>
          <div>
            <h3>Enter your Pairing Code &amp; Approve</h3>
            <p>Paste your active pairing code into the Acadmess screen and click <strong>Approve</strong>:</p>
            <div class="guide-inline-chip">
              <code id="local-guide-pairing-code">{esc(pairing_code)}</code>
              <button type="button" class="btn btn-outline btn-sm local-copy-button"
                data-copy-target="local-guide-pairing-code" data-copy-status="guide-code-copy-status"
                data-copy-label="Copy">Copy</button>
              <span id="guide-code-copy-status" class="connect-copy-status" role="status" aria-live="polite"></span>
            </div>
            <img class="connect-guide-shot" src="/ui/assets/guide/guide-acadmess-authorize.webp"
              alt="Acadmess pairing code authorization screen" onclick="openGuideLightbox(this.src, this.alt)" />
          </div>
        </div>
      </div>
    </div>
  </div>

  <div class="connect-tab-panel" data-connect-panel="claude" hidden>
    <div class="card connect-guide-card">
      <h2>Claude Desktop Configuration</h2>
      <p class="connect-guide-intro">Connect Claude Desktop directly over local STDIO — no ngrok tunnel required.</p>

      <div class="connect-guide-steps">
        <div class="connect-guide-step">
          <div class="connect-guide-num">1</div>
          <div>
            <h3>Generate your Claude Desktop config snippet</h3>
            <p>Run this command in your Acadmess folder (macOS / Linux: <code>./start.sh</code>, Windows: <code>.\\start.cmd</code>):</p>
            <div class="guide-inline-chip">
              <code id="claude-cli-cmd">./start.sh claude-config local-owner@acadmess.invalid</code>
              <button type="button" class="btn btn-outline btn-sm local-copy-button"
                data-copy-target="claude-cli-cmd" data-copy-status="claude-cmd-copy-status"
                data-copy-label="Copy">Copy</button>
              <span id="claude-cmd-copy-status" class="connect-copy-status" role="status" aria-live="polite"></span>
            </div>
          </div>
        </div>

        <div class="connect-guide-step">
          <div class="connect-guide-num">2</div>
          <div>
            <h3>Paste into <code>claude_desktop_config.json</code></h3>
            <p>Open your Claude Desktop config file and merge the printed <code>mcpServers</code> block:</p>
            <ul>
              <li><strong>macOS:</strong> <code>~/Library/Application Support/Claude/claude_desktop_config.json</code></li>
              <li><strong>Windows:</strong> <code>%APPDATA%\\Claude\\claude_desktop_config.json</code></li>
            </ul>
            <pre class="code-block" id="claude-json-snippet">{{
  "mcpServers": {{
    "acadmess": {{
      "command": "docker",
      "args": ["exec", "-i", "acadmess-local-app", "acadmess", "mcp", "serve", "--stdio"]
    }}
  }}
}}</pre>
            <div style="margin-top:8px;display:flex;align-items:center;gap:8px;">
              <button type="button" class="btn btn-outline btn-sm local-copy-button"
                data-copy-target="claude-json-snippet" data-copy-status="claude-json-copy-status"
                data-copy-label="Copy JSON">Copy JSON</button>
              <span id="claude-json-copy-status" class="connect-copy-status" role="status" aria-live="polite"></span>
            </div>
          </div>
        </div>

        <div class="connect-guide-step">
          <div class="connect-guide-num">3</div>
          <div>
            <h3>Restart Claude Desktop</h3>
            <p>Quit and reopen Claude Desktop. Acadmess tools (Library search + Quick Upload) will appear under the MCP tools icon.</p>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>
"""

    connect_js = """
async function copyLocalIntegrationText(button) {
  const target = document.getElementById(button.dataset.copyTarget);
  const status = document.getElementById(button.dataset.copyStatus);
  if (!target) return;
  const text = target.textContent.trim();
  const baseLabel = button.dataset.copyLabel || 'Copy';
  const showSuccess = () => {
    button.classList.remove('copy-failed');
    button.classList.add('is-copied');
    button.textContent = 'Copied';
    if (status) { status.textContent = 'Copied'; status.classList.remove('is-error'); }
    window.setTimeout(() => {
      button.classList.remove('is-copied');
      button.textContent = baseLabel;
      if (status) status.textContent = '';
    }, 1800);
  };
  try {
    await navigator.clipboard.writeText(text);
    showSuccess();
  } catch (err) {
    button.classList.add('copy-failed');
    if (status) { status.textContent = 'Copy blocked'; status.classList.add('is-error'); }
  }
}

document.querySelectorAll('.connect-tab').forEach((tab) => {
  tab.addEventListener('click', () => {
    const target = tab.dataset.connectTab;
    document.querySelectorAll('.connect-tab').forEach((btn) => {
      const active = btn.dataset.connectTab === target;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    document.querySelectorAll('.connect-tab-panel').forEach((panel) => {
      panel.hidden = panel.dataset.connectPanel !== target;
    });
  });
});

const localNgrokForm = document.getElementById('local-ngrok-form');
if (localNgrokForm) {
  localNgrokForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const input = document.getElementById('local-ngrok-token');
    const btn = document.getElementById('local-ngrok-connect-btn');
    const status = document.getElementById('local-ngrok-status');
    const token = (input?.value || '').trim();
    if (!token) {
      if (status) { status.textContent = 'Please paste your ngrok authtoken.'; status.classList.add('is-error'); }
      return;
    }
    if (btn) btn.disabled = true;
    if (status) { status.textContent = 'Verifying token and starting ngrok tunnel...'; status.classList.remove('is-error'); }
    try {
      const response = await fetch('/api/local/ngrok/connect', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({authtoken: token}),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (status) { status.textContent = data.detail || 'Could not connect ngrok.'; status.classList.add('is-error'); }
        return;
      }
      const mcpUrlEl = document.getElementById('local-mcp-url');
      const guideUrlEl = document.getElementById('local-guide-mcp-url');
      if (mcpUrlEl && data.mcp_url) mcpUrlEl.textContent = data.mcp_url;
      if (guideUrlEl && data.mcp_url) guideUrlEl.textContent = data.mcp_url;
      if (input) input.value = '';
      const badge = document.getElementById('local-ngrok-badge');
      if (badge) {
        badge.hidden = false;
        badge.classList.add('connect-status-active');
        badge.textContent = 'Connected';
      }
      if (status) {
        status.classList.remove('is-error');
        status.textContent = 'Connected! Permanent MCP URL is active and saved.';
      }
    } catch (err) {
      if (status) { status.textContent = 'Network error while connecting ngrok.'; status.classList.add('is-error'); }
    } finally {
      if (btn) btn.disabled = false;
    }
  });
}

document.querySelectorAll('.local-copy-button').forEach((button) => {
  button.addEventListener('click', () => copyLocalIntegrationText(button));
});

document.querySelectorAll('.connect-revoke').forEach((button) => button.addEventListener('click', async () => {
  if (!window.confirm('Disconnect this assistant from Acadmess?')) return;
  const response = await fetch('/api/oauth/connections/' + encodeURIComponent(button.dataset.clientId) + '/revoke', {method: 'POST'});
  if (response.ok) location.reload(); else alert('Could not revoke this connection.');
}));
"""
    return _render_page(
        ctx,
        snap,
        title="Connect AI",
        active_nav="connect",
        body_html=body_html,
        extra_script=connect_js,
    )


@router.get("/ui/settings", response_class=HTMLResponse)
def portal_settings_page(ctx: PortalUiDep) -> HTMLResponse:
    from acadmess.ingestion.pdf_parser import is_docling_available

    snap = load_portal_snapshot(ctx)
    cfg = ctx.container.settings
    deep_ready = is_docling_available()
    body_html = f"""
<div class="hero-row">
  <div>
    <h1 class="hero-title">Settings</h1>
    <p class="hero-sub">Active extraction &amp; retrieval capabilities for your local workspace. Use AcadMess Desktop Settings to download or toggle optional models.</p>
  </div>
</div>

<div class="grid-2">
  <div class="card card-pad">
    <h2 class="section-title" style="margin-bottom:12px;">Extraction Capabilities</h2>
    <div style="display:grid;gap:10px;font-size:0.9rem;color:var(--text-secondary);">
      <div><strong>Basic Text Extraction:</strong> <span class="badge pub">Enabled</span> (PDF, PPTX, DOCX, .ipynb, Images)</div>
      <div><strong>Deep Extraction (Docling + OCR):</strong> <span class="badge {'pub' if deep_ready else 'draft'}">{'Installed' if deep_ready else 'Not installed'}</span></div>
      <div><strong>Slide Rendering Mode:</strong> <span class="badge">{esc(cfg.libreoffice_mode)}</span></div>
    </div>
  </div>

  <div class="card card-pad">
    <h2 class="section-title" style="margin-bottom:12px;">Retrieval &amp; Workers</h2>
    <div style="display:grid;gap:10px;font-size:0.9rem;color:var(--text-secondary);">
      <div><strong>Cross-Encoder Reranker:</strong> <span class="badge {'pub' if cfg.reranker_enabled else 'draft'}">{'Enabled' if cfg.reranker_enabled else 'Disabled'}</span></div>
      <div><strong>Ingestion Workers:</strong> {cfg.ingestion_workers}</div>
      <div><strong>Library:</strong> {len(snap.subjects)} subjects &middot; {len(snap.docs)} documents</div>
    </div>
  </div>
</div>
"""
    return _render_page(
        ctx,
        snap,
        title="Settings",
        active_nav="settings",
        body_html=body_html,
    )
