"""Separate-route SaaS portal pages (Dashboard, Subjects, Materials, Connect, Settings, Admin)."""

# HTML and JavaScript templates are intentionally kept as readable markup.
# ruff: noqa: E501

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse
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
    icon_database,
    icon_dots,
    icon_file,
    icon_layers,
    icon_link,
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
def local_ngrok_connect(payload: LocalNgrokConnectIn, ctx: PortalUiDep) -> dict[str, str]:
    """Verify an ngrok authtoken, open the HTTPS tunnel, and persist it locally."""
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
            'onclick="openModal(\'subject-modal\')">+ Add Subject</button>'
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
            if latest_docs:
                published_count = sum(1 for doc in latest_docs if is_doc_published(doc))
                publish_target = published_count != len(latest_docs)
                document_ids = esc(json_for_html_script([str(doc.id) for doc in latest_docs]))
                action_label = (
                    "Publish to ChatGPT" if publish_target else "Unpublish from ChatGPT"
                )
                course_publish_controls = f"""
    <div class="subj-publish-control">
      <span class="subj-publish-status">{published_count} of {len(latest_docs)} latest materials published</span>
      <button type="button" class="text-action" data-document-ids="{document_ids}"
        data-publish-target="{'true' if publish_target else 'false'}"
        onclick="toggleSubjectPublished(this)">{action_label}</button>
      <span class="status-msg" role="status" aria-live="polite"></span>
    </div>"""
        s_units = snap.units_by_subj.get(s.id, [])
        s_offs = snap.offerings_by_subj.get(s.id, [])
        doc_word = "document" if len(s_docs) == 1 else "documents"
        sem_badges = "".join(
            f'<span class="badge type">{esc(o.program)} Sem {o.semester}</span>'
            for o in s_offs[:2]
        )
        preview_chip = ""
        if s_docs:
            latest = s_docs[0]
            preview_chip = (
                f'<div class="subj-preview">'
                f"{icon_file(13)}<span>{esc(latest.source_filename)}</span></div>"
            )
        else:
            preview_chip = (
                '<div style="font-size:0.78rem;color:var(--muted);">No files uploaded yet</div>'
            )

        blob = f"{s.code} {s.name} {s.term or ''} {s.university}".lower()
        cards.append(
            f"""
<div class="subject-card search-item" data-search="{esc(blob)}">
  <div>
    <div class="subj-top">
      <div class="stat-ico {subject_color_class(idx)}">{icon_book(19)}</div>
      <div style="min-width:0;">
        <h3 class="subj-title">{esc(s.code)} &mdash; {esc(s.name)}</h3>
        <div class="subj-meta">
          {len(s_docs)} {doc_word} uploaded &middot; {len(s_units)} units &middot; Active
        </div>
      </div>
    </div>
    <div style="margin-top:12px;display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
      {sem_badges}{preview_chip}
    </div>
  </div>
  <div class="subj-foot">
    <span style="font-size:0.77rem;color:var(--muted);">{esc(s.term or s.university)}</span>
    <a class="btn btn-outline btn-sm" href="/ui/subjects/{s.id}">View subject &rarr;</a>
  </div>
  {course_publish_controls}
</div>"""
        )
    return f'<div class="subject-grid">{"".join(cards)}</div>'


def _render_materials_card(
    ctx: PortalContext,
    snap: PortalSnapshot,
    *,
    title: str = "Recent Materials",
    limit: int | None = None,
    show_status_filter: bool = False,
    footer_link: str = "",
) -> str:
    docs = snap.docs[:limit] if limit is not None else snap.docs
    is_group_ws = ctx.active_workspace is not None and ctx.active_workspace.kind == "group"
    uploader_names = {
        u.id: (u.full_name.strip() or u.email.split("@")[0])
        for _mem, u in snap.members
    }
    rows: list[str] = []
    for doc in docs:
        pub = is_doc_published(doc)
        ver = doc_version_num(doc)
        ext = "pptx" if doc.source_filename.lower().endswith(".pptx") else (
            "docx" if doc.source_filename.lower().endswith(".docx") else "pdf"
        )
        processing_label = doc_processing_label(doc)
        status_pill = (
            f'<span class="badge type">{processing_label}</span>'
            if processing_label is not None
            else (
                f'<span class="badge pub">{icon_check(12)} Published</span>'
                if pub
                else '<span class="badge draft">Draft</span>'
            )
        )
        next_pub = "false" if pub else "true"
        pub_lbl = "Unpublish" if pub else "Publish"
        uploader_id = getattr(doc, "uploaded_by_user_id", None)
        uploader_lbl = ""
        if is_group_ws and uploader_id is not None:
            who = (
                "You"
                if ctx.user is not None and uploader_id == ctx.user.id
                else uploader_names.get(uploader_id, "Member")
            )
            uploader_lbl = f" &middot; Uploaded by {esc(who)}"

        if ctx.can_edit_courses:
            can_mod = ctx.can_modify_document(doc)
            name_html = (
                f'<a href="/ui/documents/{doc.id}" style="font-weight:600;color:var(--text);">'
                f"{esc(doc.title)}</a>"
                f'<div style="font-size:0.76rem;color:var(--muted);">'
                f"{esc(doc.source_filename)}{uploader_lbl}</div>"
            )
            mod_actions = (
                f"""
    <button type="button" class="popover-item"
      onclick="toggleDocPublish('{doc.id}', {next_pub})">{pub_lbl}</button>
    <button type="button" class="popover-item"
      data-subject-code="{esc(doc.subject.code)}"
      data-university="{esc(doc.subject.university)}"
      data-parent-doc-id="{doc.id}"
      onclick="openUploadModalFromEl(this)">
      + Upload New Version</button>
    <button type="button" class="popover-item danger"
      data-doc-id="{doc.id}"
      data-doc-title="{esc(doc.title)}"
      onclick="deleteDocFromEl(this)">Delete</button>"""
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
    data-ext="{ext}" data-status="{'published' if pub else 'draft'}" data-search="{esc(blob)}">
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
        "No materials uploaded yet.</td></tr>"
    )
    status_sel = (
        '<select id="mat-status-filter" class="form-select" '
        'style="width:auto;padding:5px 10px;font-size:0.82rem;">'
        '<option value="">All Statuses</option>'
        '<option value="published">Published</option>'
        '<option value="draft">Draft</option></select>'
        if show_status_filter
        else ""
    )

    return f"""
<div class="section-hdr">
  <h2 class="section-title">{esc(title)}</h2>
  <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
    <div class="seg-pills" id="mat-type-pills">
      <button type="button" class="seg-pill active" data-mat-filter="all">All</button>
      <button type="button" class="seg-pill" data-mat-filter="slides">Slides</button>
      <button type="button" class="seg-pill" data-mat-filter="pdf">PDFs</button>
      <button type="button" class="seg-pill" data-mat-filter="docx">Docs</button>
    </div>
    {status_sel}
    <div class="search-shell" style="width:210px;">
      <span class="search-ico">{icon_book(0) if False else ""}</span>
      <input id="mat-inline-search" class="inline-search" style="padding-left:12px;"
        type="search" placeholder="Search materials..." />
    </div>
  </div>
</div>
<div class="card" style="overflow-x:auto;">
  <table class="data-table">
    <thead>
      <tr>
        <th>Name</th><th>Subject</th><th>Type</th><th>Version</th>
        <th>Status</th><th>Uploaded</th><th style="text-align:right;"></th>
      </tr>
    </thead>
    <tbody>{tbody}</tbody>
  </table>
  {footer_link}
</div>"""


_MATERIALS_FILTER_JS = """
let activeMatFilter = 'all';
async function toggleSubjectPublished(button) {
  const docIds = JSON.parse(button.dataset.documentIds || '[]');
  const target = button.dataset.publishTarget === 'true';
  const status = button.parentElement.querySelector('.status-msg');
  if (!docIds.length) return;
  button.disabled = true;
  if (status) { status.classList.remove('err'); status.textContent = 'Updating course materials…'; }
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
    if (status) { status.classList.add('err'); status.textContent = 'Could not update every material. Refresh to see the saved status.'; }
  }
}

function applyMaterialFilters() {
  const inlineQ = (document.getElementById('mat-inline-search')?.value || '').trim().toLowerCase();
  const topQ = (document.getElementById('global-search-input')?.value || '').trim().toLowerCase();
  const q = inlineQ || topQ;
  const st = document.getElementById('mat-status-filter')?.value || '';
  document.querySelectorAll('tr.mat-row').forEach(tr => {
    const matchQ = !q || (tr.dataset.search || '').includes(q);
    const f = activeMatFilter;
    const matchType =
      f === 'all' ||
      (f === 'slides' && (tr.dataset.docType === 'slides' || tr.dataset.ext === 'pptx')) ||
      (f === 'pdf' && tr.dataset.ext === 'pdf') ||
      (f === 'docx' && tr.dataset.ext === 'docx');
    const matchSt = !st || tr.dataset.status === st;
    tr.style.display = (matchQ && matchType && matchSt) ? '' : 'none';
  });
}
window.applyPageSearch = (q) => {
  document.querySelectorAll('.subject-card.search-item').forEach(card => {
    card.style.display = (!q || (card.dataset.search || '').includes(q)) ? '' : 'none';
  });
  applyMaterialFilters();
};
document.querySelectorAll('#mat-type-pills .seg-pill').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#mat-type-pills .seg-pill').forEach(
      b => b.classList.remove('active')
    );
    btn.classList.add('active');
    activeMatFilter = btn.dataset.matFilter || 'all';
    applyMaterialFilters();
  });
});
document.getElementById('mat-inline-search')?.addEventListener('input', applyMaterialFilters);
document.getElementById('mat-status-filter')?.addEventListener('change', applyMaterialFilters);
"""


@router.get("/app", response_class=HTMLResponse)
def portal_dashboard(ctx: PortalUiDep) -> HTMLResponse:
    snap = load_portal_snapshot(ctx)
    first_name = "there"
    if ctx.user and ctx.user.full_name.strip():
        first_name = ctx.user.full_name.strip().split()[0]
    elif ctx.user is None:
        first_name = "Admin"

    active_ws = ctx.active_workspace
    is_teacher = active_ws is not None and active_ws.kind == "university" and ctx.role == "teacher"
    is_student = active_ws is not None and active_ws.kind == "university" and ctx.role == "student"

    subtitle = "Manage your subjects and study materials."
    role_banner = ""
    if is_teacher and active_ws is not None:
        subtitle = f"Manage your assigned subjects in {active_ws.name}."
    elif is_student and ctx.active_membership is not None:
        subtitle = (
            f"Read-only enrolled courses for "
            f"{ctx.active_membership.program or 'your program'} "
            f"(Sem {ctx.active_membership.current_semester or '—'})."
        )
        role_banner = (
            f'<div class="hint-banner"><strong>Student View</strong> &middot; '
            f'Program: <strong>{esc(ctx.active_membership.program or "—")}</strong> &middot; '
            f'Semester: <strong>Sem {esc(ctx.active_membership.current_semester or "—")}</strong>. '
            f"Showing only published materials authorized for your current semester.</div>"
        )

    ctas: list[str] = []
    if ctx.can_edit_courses:
        ctas.append(
            f'<button type="button" class="btn btn-primary" '
            f'onclick="openUploadModal()">{icon_upload(15)}<span>Upload Material</span></button>'
        )
    if ctx.can_create_subject:
        ctas.append(
            f'<button type="button" class="btn btn-outline" '
            f'onclick="openModal(\'subject-modal\')">{icon_plus(15)}'
            f"<span>Add Subject</span></button>"
        )
    ctas.append(
        f'<a class="btn btn-outline" href="/ui/connect">'
        f"{icon_link(15)}<span>Connect LLM</span></a>"
    )

    fourth_kpi = (
        f'<div class="kpi-cell"><div class="stat-ico ico-slate">{icon_database(19)}</div>'
        f'<div><div class="kpi-val">'
        f'{"Unlimited" if snap.quota.max_storage_bytes <= 0 else f"{snap.quota.used_mb} / {snap.quota.max_mb:g} MB"}'
        f"</div>"
        f'<div class="kpi-sub">'
        f'{f"{snap.quota.used_mb} MB used" if snap.quota.max_storage_bytes <= 0 else f"{snap.quota.percent_used}% Storage used"}'
        f"</div></div></div>"
        if snap.quota is not None
        else f'<div class="kpi-cell"><div class="stat-ico ico-amber">{icon_file(19)}</div>'
        f'<div><div class="kpi-val">{snap.draft_count} Draft</div>'
        f'<div class="kpi-sub">Staged versions</div></div></div>'
    )

    pub_word = "Published Doc" if snap.published_count == 1 else "Published Docs"
    new_subj_link = (
        '<button type="button" class="text-action" onclick="openModal(\'subject-modal\')">'
        "+ New</button>"
        if ctx.can_create_subject
        else '<a class="text-action" href="/ui/subjects">View all &rarr;</a>'
    )
    more_mats_footer = (
        '<div style="padding:10px 16px;border-top:1px solid var(--border);text-align:right;">'
        '<a class="text-action" href="/ui/materials">View all materials &rarr;</a></div>'
        if len(snap.docs) > 8
        else ""
    )

    body_html = f"""
{role_banner}
<div class="hero-row">
  <div>
    <h1 class="hero-title">Welcome back, {esc(first_name)} &#128075;</h1>
    <p class="hero-sub">{esc(subtitle)}</p>
  </div>
  <div class="cta-row">{"".join(ctas)}</div>
</div>

<div class="kpi-strip">
  <div class="kpi-cell">
    <div class="stat-ico ico-blue">{icon_book(19)}</div>
    <div>
      <div class="kpi-val">{len(snap.subjects)} Subjects</div>
      <div class="kpi-sub">Active courses</div>
    </div>
  </div>
  <div class="kpi-cell">
    <div class="stat-ico ico-slate">{icon_layers(19)}</div>
    <div>
      <div class="kpi-val">{len(snap.units)} Units</div>
      <div class="kpi-sub">Study units</div>
    </div>
  </div>
  <div class="kpi-cell">
    <div class="stat-ico ico-purple">{icon_file(19)}</div>
    <div>
      <div class="kpi-val">{snap.published_count} {pub_word}</div>
      <div class="kpi-sub">Study materials</div>
    </div>
  </div>
  {fourth_kpi}
</div>

<div class="section-hdr">
  <h2 class="section-title">Your Subjects</h2>
  {new_subj_link}
</div>
{_render_subject_cards(ctx, snap, limit=6)}

{_render_materials_card(
    ctx, snap, title="Recent Materials", limit=8, footer_link=more_mats_footer
)}
"""
    return _render_page(
        ctx,
        snap,
        title="Dashboard",
        active_nav="dashboard",
        body_html=body_html,
        extra_script=_MATERIALS_FILTER_JS,
    )


@router.get("/ui/subjects", response_class=HTMLResponse)
def portal_subjects_page(ctx: PortalUiDep) -> HTMLResponse:
    snap = load_portal_snapshot(ctx)
    add_btn = (
        f'<button type="button" class="btn btn-primary" '
        f'onclick="openModal(\'subject-modal\')">{icon_plus(15)}<span>Add Subject</span></button>'
        if ctx.can_create_subject
        else ""
    )
    body_html = f"""
<div class="hero-row">
  <div>
    <h1 class="hero-title">Subjects</h1>
    <p class="hero-sub">Browse and manage courses, units, and uploaded lecture decks.</p>
  </div>
  <div class="cta-row">{add_btn}</div>
</div>
{_render_subject_cards(ctx, snap)}
"""
    search_js = """
window.applyPageSearch = (q) => {
  document.querySelectorAll('.subject-card.search-item').forEach(card => {
    card.style.display = (!q || (card.dataset.search || '').includes(q)) ? '' : 'none';
  });
};"""
    return _render_page(
        ctx,
        snap,
        title="Subjects",
        active_nav="subjects",
        body_html=body_html,
        extra_script=_MATERIALS_FILTER_JS + search_js,
    )


@router.get("/ui/materials", response_class=HTMLResponse)
def portal_materials_page(ctx: PortalUiDep, q: str = Query(default="")) -> HTMLResponse:
    snap = load_portal_snapshot(ctx)
    up_btn = (
        f'<button type="button" class="btn btn-primary" '
        f'onclick="openUploadModal()">{icon_upload(15)}<span>Upload Material</span></button>'
        if ctx.can_edit_courses
        else ""
    )
    body_html = f"""
<div class="hero-row">
  <div>
    <h1 class="hero-title">Materials &amp; Versions</h1>
    <p class="hero-sub">
      Inspect rendered slides, manage Draft vs Published versions, and upload updates.
    </p>
  </div>
  <div class="cta-row">{up_btn}</div>
</div>
{_render_materials_card(
    ctx,
    snap,
    title=f"All Materials ({len(snap.docs)})",
    show_status_filter=ctx.include_unpublished,
)}
"""
    init_js = _MATERIALS_FILTER_JS + (
        "\nconst initSearch = document.getElementById('global-search-input')?.value || '';"
        "\nif (initSearch) { applyMaterialFilters(); }"
    )
    return _render_page(
        ctx,
        snap,
        title="Materials",
        active_nav="materials",
        body_html=body_html,
        search_query=q,
        extra_script=init_js,
    )


@router.get("/ui/connect", response_class=HTMLResponse)
def portal_connect_page(request: Request, ctx: PortalUiDep) -> HTMLResponse:
    snap = load_portal_snapshot(ctx)
    mcp_url = f"{ctx.container.settings.public_base_url.rstrip('/')}/mcp/"
    if ctx.container.settings.deployment_mode == "local":
        pairing_code = issue_local_mcp_pairing_code(
            request.app, ctx.user.id, ctx.active_workspace.id
        )
        active_tokens: list[OAuthToken] = []
        clients: list[OAuthClient] = []
        with ctx.container.session_provider() as session:
            active_tokens = list(
                session.scalars(
                    select(OAuthToken).where(
                        OAuthToken.user_id == ctx.user.id,
                        OAuthToken.revoked.is_(False),
                    )
                ).all()
            )
            client_ids = {token.client_id for token in active_tokens}
            if client_ids:
                clients = list(
                    session.scalars(
                        select(OAuthClient).where(OAuthClient.client_id.in_(client_ids))
                    ).all()
                )
        client_names = {
            client.client_id: str(
                (client.client_info_json or {}).get("client_name") or "MCP client"
            )
            for client in clients
        }
        connections = "".join(
            f'<div class="connect-authorization-row"><strong>{esc(client_names.get(token.client_id, "MCP client"))}</strong>'
            f'<span class="connect-status connect-status-active">Authorized</span>'
            f'<button type="button" class="btn btn-outline btn-sm connect-revoke" data-client-id="{esc(token.client_id)}">Disconnect</button></div>'
            for token in active_tokens
        ) or '<div class="connect-status connect-status-idle">No external MCP clients authorized</div>'
        has_saved_ngrok = load_saved_ngrok_token(ctx.container.settings) is not None
        ngrok_connected = bool(
            get_active_tunnel_url()
            or (mcp_url.startswith("https://") and "ngrok" in mcp_url)
        )
        ngrok_badge_html = (
            '<span id="local-ngrok-badge" class="connect-status connect-status-active">Connected</span>'
            if ngrok_connected
            else '<span id="local-ngrok-badge" class="connect-status" hidden>Connected</span>'
        )
        ngrok_status_text = (
            "Connected! Your permanent ngrok URL is active and saved for future restarts."
            if ngrok_connected
            else (
                "ngrok token saved. Paste a new authtoken anytime to reconnect or replace it."
                if has_saved_ngrok
                else "Paste your free ngrok authtoken to get a permanent HTTPS URL that stays the same across restarts."
            )
        )
        tunnel_instructions = (
            f'Your HTTPS endpoint is <code id="local-mcp-url-inline">{esc(mcp_url)}</code>.'
            if mcp_url.startswith("https://")
            else "ChatGPT Cloud cannot access localhost. Paste your free ngrok authtoken below to get a permanent HTTPS URL instantly."
        )
        body_html = f"""
<section class="connect-page" aria-labelledby="connect-page-title">
 <header class="connect-page-header"><div><div class="connect-eyebrow">Local integrations</div><h1 id="connect-page-title" class="hero-title">Connect an AI assistant</h1>
 <p class="hero-sub">Your local application needs no Acadmess login. An external assistant still needs its own account and a one-time approval from this local page.</p></div></header>
 <div class="connect-tabs" role="tablist" aria-label="Integrations sections">
  <button type="button" class="connect-tab is-active" role="tab" aria-selected="true" data-connect-tab="connection">Connection</button>
  <button type="button" class="connect-tab" role="tab" aria-selected="false" data-connect-tab="guide">ChatGPT Setup Guide</button>
 </div>
 <div class="connect-tab-panel" data-connect-panel="connection">
  <section class="card connect-url-card"><h2>Local MCP endpoint</h2><div class="connect-url-control"><code id="local-mcp-url">{esc(mcp_url)}</code><button type="button" class="btn btn-primary local-copy-button" data-copy-target="local-mcp-url" data-copy-status="local-url-copy-status" data-copy-label="Copy URL" aria-label="Copy MCP endpoint URL">Copy URL</button><span id="local-url-copy-status" class="connect-copy-status" role="status" aria-live="polite"></span></div><p id="local-tunnel-instructions">{tunnel_instructions}</p>
  <ol><li>Add the HTTPS endpoint as a custom MCP connector in ChatGPT or another remote client.</li><li>When the client opens Acadmess authorization, enter this one-time approval code:</li></ol>
  <div class="local-pair-code"><div class="local-pair-code-main"><span class="local-pair-code-label">One-time approval code</span><code id="local-pairing-code">{esc(pairing_code)}</code><span class="local-pair-code-expiry">Expires in 10 minutes · one use</span></div><div class="local-pair-code-actions"><button type="button" class="btn btn-outline local-copy-button" data-copy-target="local-pairing-code" data-copy-status="local-code-copy-status" data-copy-label="Copy code" aria-label="Copy one-time approval code">Copy code</button><span id="local-code-copy-status" class="connect-copy-status" role="status" aria-live="polite"></span></div></div>
  <p>ChatGPT requires your own access and any applicable workspace permissions. This code grants the displayed personal workspace to the client requesting access.</p></section>
  <section class="card connect-url-card"><div class="connect-url-heading"><h2>Permanent URL with ngrok</h2>{ngrok_badge_html}</div>
  <p class="muted" style="margin-top:6px;">No terminal setup needed. Sign up or log in to ngrok, copy your authtoken, and paste it below.</p>
  <div style="margin-top:8px;">
   <a class="btn btn-outline btn-sm" href="https://dashboard.ngrok.com/get-started/your-authtoken" target="_blank" rel="noopener noreferrer">Get ngrok token &nearr;</a>
  </div>
  <form id="local-ngrok-form" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:12px;">
   <input id="local-ngrok-token" type="password" class="form-input" style="flex:1;min-width:240px;" placeholder="Paste your ngrok authtoken..." autocomplete="off" required />
   <button type="submit" id="local-ngrok-connect-btn" class="btn btn-primary">Connect</button>
  </form>
  <div id="local-ngrok-status" class="connect-copy-status" style="margin-top:8px;min-height:18px;" role="status" aria-live="polite">{esc(ngrok_status_text)}</div></section>
  <section class="card"><h2>Connection status</h2><div class="connect-auth-list">{connections}</div>
  <p class="muted">Only clients that completed OAuth appear as authorized here. Use Disconnect to revoke their tokens.</p></section>
  <section class="card connect-troubleshooting"><h2>Privacy</h2><p>Files and embeddings stay on this computer. When you ask an external LLM a question, Acadmess sends the retrieved passages and your query to that provider for its response. Never share the temporary tunnel URL or approval code.</p></section>
 </div>
 <div class="connect-tab-panel" data-connect-panel="guide" hidden>
  <section class="card connect-guide-card">
   <h2>How to connect AcadMess to ChatGPT</h2>
   <p class="connect-guide-intro">Follow these steps once in ChatGPT. Copy your HTTPS URL and one-time approval code from the <strong>Connection</strong> tab.</p>
   <div class="connect-guide-steps">
    <div class="connect-guide-step">
     <span class="connect-guide-num">1</span>
     <div>
      <h3>Open Plugins and click Add custom MCP server</h3>
      <p>In ChatGPT, open <strong>Plugins</strong> (or <strong>Settings &rarr; Connectors</strong>), click the <strong>+</strong> button, and choose <strong>Add custom MCP server</strong>.</p>
     </div>
    </div>
    <div class="connect-guide-step">
     <span class="connect-guide-num">2</span>
     <div>
      <h3>Enter your AcadMess server details</h3>
      <ul>
       <li><strong>Name:</strong> <code>AcadMess</code></li>
       <li><strong>Connection:</strong> Keep <strong>Server URL</strong> selected and paste your HTTPS URL ending with <code>/mcp/</code> (<code id="local-guide-mcp-url">{esc(mcp_url)}</code>)</li>
       <li><strong>Authentication:</strong> Keep <code>OAuth</code> selected</li>
       <li>Check <strong>I understand and want to continue</strong>, then click <strong>Create as a plugin</strong>.</li>
      </ul>
      <img class="connect-guide-shot" src="/ui/assets/guide/guide-chatgpt-add-mcp.webp" alt="ChatGPT Add custom MCP server form filled with AcadMess and Server URL" loading="lazy" />
     </div>
    </div>
    <div class="connect-guide-step">
     <span class="connect-guide-num">3</span>
     <div>
      <h3>Continue to AcadMess authorization</h3>
      <p>When ChatGPT prompts to connect to your plugin, click <strong>Continue</strong> to open the AcadMess authorization page.</p>
      <img class="connect-guide-shot" src="/ui/assets/guide/guide-chatgpt-continue.webp" alt="ChatGPT Continue prompt to open AcadMess authorization" loading="lazy" />
     </div>
    </div>
    <div class="connect-guide-step">
     <span class="connect-guide-num">4</span>
     <div>
      <h3>Enter your one-time approval code</h3>
      <p>Paste the <strong>One-time approval code</strong> from the <strong>Connection</strong> tab (expires in 10 minutes) and click <strong>Authorize local workspace</strong>. ChatGPT will redirect back and appear as <strong>Authorized</strong> under Connection status.</p>
      <img class="connect-guide-shot" src="/ui/assets/guide/guide-acadmess-authorize.webp" alt="AcadMess Authorize your local library form with one-time approval code input" loading="lazy" />
     </div>
    </div>
   </div>
  </section>
 </div>
</section>"""
        connect_js = """
async function copyLocalIntegrationText(button) {
  const target = document.getElementById(button.dataset.copyTarget);
  const status = document.getElementById(button.dataset.copyStatus);
  if (!target) return;
  const value = target.textContent.trim();
  const label = button.dataset.copyLabel || 'Copy';
  const announce = (message, copied, failed = false) => {
    button.textContent = copied ? 'Copied!' : label;
    button.classList.toggle('is-copied', copied);
    button.classList.toggle('copy-failed', failed);
    if (status) {
      status.textContent = message;
      status.classList.toggle('is-error', failed);
    }
  };
  try {
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard API unavailable');
      await navigator.clipboard.writeText(value);
    } catch (clipboardError) {
      const field = document.createElement('textarea');
      field.value = value;
      field.setAttribute('readonly', '');
      field.style.position = 'fixed';
      field.style.opacity = '0';
      document.body.appendChild(field);
      field.select();
      const copied = document.execCommand('copy');
      field.remove();
      if (!copied) throw clipboardError;
    }
    announce('Copied to clipboard.', true);
  } catch (error) {
    announce('Copy failed. Select the text and copy it manually.', false, true);
    return;
  }
  window.setTimeout(() => announce('', false), 2200);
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
      const instrEl = document.getElementById('local-tunnel-instructions');
      if (mcpUrlEl && data.mcp_url) mcpUrlEl.textContent = data.mcp_url;
      if (guideUrlEl && data.mcp_url) guideUrlEl.textContent = data.mcp_url;
      if (instrEl && data.mcp_url) {
        instrEl.textContent = '';
        instrEl.append('Your HTTPS endpoint is ');
        const codeEl = document.createElement('code');
        codeEl.id = 'local-mcp-url-inline';
        codeEl.textContent = data.mcp_url;
        instrEl.append(codeEl, '.');
      }
      if (input) input.value = '';
      const badge = document.getElementById('local-ngrok-badge');
      if (badge) {
        badge.hidden = false;
        badge.classList.add('connect-status-active');
        badge.textContent = 'Connected';
      }
      if (status) {
        status.classList.remove('is-error');
        status.textContent = 'Connected! Permanent MCP URL is active and saved for future restarts.';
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
            title="Local integrations",
            active_nav="connect",
            body_html=body_html,
            extra_script=connect_js,
        )

    active_tokens = []
    oauth_clients: list[OAuthClient] = []
    if ctx.user is not None:
        with ctx.container.session_provider() as session:
            active_tokens = list(
                session.scalars(
                    select(OAuthToken).where(
                        OAuthToken.user_id == ctx.user.id,
                        OAuthToken.revoked.is_(False),
                    )
                ).all()
            )
            client_ids = {token.client_id for token in active_tokens}
            if client_ids:
                oauth_clients = list(
                    session.scalars(
                        select(OAuthClient).where(OAuthClient.client_id.in_(client_ids))
                    ).all()
                )

    workspace_names = {str(workspace.id): workspace.name for workspace, _ in ctx.memberships}
    tokens_by_client: dict[str, list[OAuthToken]] = {}
    for token in active_tokens:
        tokens_by_client.setdefault(token.client_id, []).append(token)

    connection_rows: list[dict[str, str]] = []
    client_by_id = {client.client_id: client for client in oauth_clients}
    for client_id, tokens in tokens_by_client.items():
        client = client_by_id.get(client_id)
        client_info = client.client_info_json if client else {}
        name = str(client_info.get("client_name") or "External AI assistant")
        workspace_ids = {
            str(workspace_id)
            for token in tokens
            for workspace_id in (token.authorized_workspace_ids_json or [])
        }
        names = sorted(
            workspace_names[workspace_id]
            for workspace_id in workspace_ids
            if workspace_id in workspace_names
        )
        connection_rows.append(
            {
                "client_id": client_id,
                "name": name,
                "workspaces": ", ".join(names) if names else "No current workspace access",
            }
        )

    def _render_connections(provider: str) -> str:
        provider_clients = [
            connection
            for connection in connection_rows
            if provider in connection["name"].lower()
            or (provider == "chatgpt" and "openai" in connection["name"].lower())
            or (provider == "claude" and "anthropic" in connection["name"].lower())
        ]
        if not provider_clients:
            return '<div class="connect-status connect-status-idle"><span class="connect-status-dot"></span>Not connected</div>'
        return "".join(
            f"""
<div class="connect-authorization-row">
  <div class="connect-auth-main"><span class="connect-status connect-status-active"><span class="connect-status-dot"></span>Authorized</span>
    <strong>{esc(connection['name'])}</strong><span class="connect-auth-scope">Workspaces: {esc(connection['workspaces'])}</span>
  </div>
  <button type="button" class="btn btn-outline btn-sm connect-revoke" data-client-id="{esc(connection['client_id'])}">Disconnect</button>
</div>"""
            for connection in provider_clients
        )

    chatgpt_connections = _render_connections("chatgpt")
    claude_connections = _render_connections("claude")
    known_ids = {
        connection["client_id"]
        for connection in connection_rows
        if "chatgpt" in connection["name"].lower()
        or "openai" in connection["name"].lower()
        or "claude" in connection["name"].lower()
        or "anthropic" in connection["name"].lower()
    }
    other_connections = "".join(
        f"""
<div class="connect-authorization-row">
  <div class="connect-auth-main"><span class="connect-status connect-status-active"><span class="connect-status-dot"></span>Authorized</span>
    <strong>{esc(connection['name'])}</strong><span class="connect-auth-scope">Workspaces: {esc(connection['workspaces'])}</span>
  </div>
  <button type="button" class="btn btn-outline btn-sm connect-revoke" data-client-id="{esc(connection['client_id'])}">Disconnect</button>
</div>"""
        for connection in connection_rows
        if connection["client_id"] not in known_ids
    )

    current_workspace = (
        f"""<div class="connect-workspace-main"><span class="connect-workspace-icon">{icon_book(18)}</span>
    <div><span class="connect-field-label">Active workspace</span><strong>{esc(ctx.active_workspace.name)}</strong></div></div>
  <div class="connect-workspace-meta"><span class="badge type">{esc(ctx.active_workspace.kind.title())}</span><span class="badge">{esc(ctx.role.title())}</span></div>"""
        if ctx.active_workspace is not None
        else f"""<div class="connect-workspace-main"><span class="connect-workspace-icon">{icon_book(18)}</span>
    <div><span class="connect-field-label">Active workspace</span><strong>None selected</strong></div></div>
  <div class="connect-workspace-meta"><span class="badge">Choose a workspace from the switcher</span></div>"""
    )
    scope_text = (
        f"{len(ctx.allowed_subject_ids)} authorized subjects in this workspace"
        if ctx.allowed_subject_ids is not None
        else "All materials available to your current workspace role"
    )
    guide_url = esc(mcp_url)

    body_html = f"""
<section class="connect-page" aria-labelledby="connect-page-title">
  <header class="connect-page-header">
    <div><div class="connect-eyebrow">Acadmess MCP</div><h1 id="connect-page-title" class="hero-title">Connect your AI assistants</h1>
      <p class="hero-sub">ChatGPT and Claude can access the Acadmess materials you authorize through MCP.</p>
    </div>
  </header>

  <section class="card connect-scope-card" aria-label="Current workspace and access scope">
    <div class="connect-scope-workspace">{current_workspace}</div>
    <div class="connect-scope-description"><span class="connect-field-label">Current access scope</span><strong>{esc(scope_text)}</strong>
      <p>When an assistant connects, you choose specific workspace(s) on Acadmess’s authorization screen. It can only access the workspaces you select.</p>
    </div>
  </section>

  <section class="card connect-url-card" aria-labelledby="connect-url-title">
    <div class="connect-url-heading"><div><h2 id="connect-url-title">Your MCP server URL</h2><p>Copy this URL into your assistant’s connector settings.</p></div>
      <span class="connect-url-secure">OAuth protected</span>
    </div>
    <div class="connect-url-control"><code id="mcp-endpoint-url">{guide_url}</code><button type="button" class="btn btn-primary" onclick="copyMcpUrl()">Copy URL</button><span id="copy-mcp-msg" class="connect-copy-status" role="status" aria-live="polite"></span></div>
  </section>

  <div class="connect-provider-grid">
    <section class="card connect-provider-card" aria-labelledby="chatgpt-title">
      <header class="connect-provider-heading"><span class="connect-provider-icon connect-chatgpt-icon">G</span><div><h2 id="chatgpt-title">ChatGPT</h2><p>Connect as a custom MCP connector.</p></div></header>
      <div class="connect-auth-list">{chatgpt_connections}</div>
      <ol class="connect-steps" aria-label="ChatGPT setup steps">
        <li><span>1</span><div><strong>Open ChatGPT connector settings</strong><details><summary>Show details</summary><p>Open Settings and find Apps or Plugins. Choose Add custom MCP server (some accounts show Apps → Create).</p></details></div></li>
        <li><span>2</span><div><strong>Add Acadmess with the URL above</strong><details><summary>Show details</summary><p>Enter a name, paste the server URL, choose OAuth sign-in, then create the connector.</p></details></div></li>
        <li><span>3</span><div><strong>Authorize, then ask about your materials</strong><details><summary>Show details</summary><p>Sign in to Acadmess and select the specific workspace(s) ChatGPT may access. Then add Acadmess in a chat and ask about those study materials. You can disconnect it here later.</p></details></div></li>
      </ol>
    </section>

    <section class="card connect-provider-card" aria-labelledby="claude-title">
      <header class="connect-provider-heading"><span class="connect-provider-icon connect-claude-icon">C</span><div><h2 id="claude-title">Claude</h2><p>Connect Acadmess as a remote MCP server.</p></div></header>
      <div class="connect-auth-list">{claude_connections}</div>
      <ol class="connect-steps connect-steps-claude" aria-label="Claude setup guide">
        <li><span>1</span><div><strong>Open Claude connector settings</strong><details><summary>Show details</summary><p>Open Settings → Connectors (or Customize → Connectors) and choose Add custom connector.</p></details></div></li>
        <li><span>2</span><div><strong>Add the Acadmess server URL</strong><details><summary>Show details</summary><p>Paste the URL shown above and use OAuth as the sign-in method.</p></details></div></li>
        <li><span>3</span><div><strong>Authorize, then use Acadmess in a chat</strong><details><summary>Show details</summary><p>Sign in to Acadmess, select the workspace(s) Claude may access, then choose the Acadmess connector in a chat and ask about those materials.</p></details></div></li>
      </ol>
    </section>
  </div>

  {f'<section class="card connect-provider-card connect-other-card" aria-labelledby="other-connect-title"><div class="connect-provider-heading"><span class="connect-provider-icon">{icon_link(17)}</span><div><h2 id="other-connect-title">Other authorized assistants</h2><p>OAuth connections made by other MCP clients.</p></div></div><div class="connect-auth-list">{other_connections}</div></section>' if other_connections else ''}

  <details class="card connect-troubleshooting">
    <summary><span><strong>Troubleshooting</strong><small>Quick fixes if your assistant cannot connect</small></span></summary>
    <ul><li>Confirm the assistant is using the complete MCP URL shown above.</li><li>Complete Acadmess sign-in and select at least one workspace during authorization.</li><li>If access was revoked, remove and add the connector again to authorize it.</li></ul>
  </details>
</section>"""
    connect_js = """
document.querySelectorAll('.connect-revoke').forEach((button) => {
  button.addEventListener('click', async () => {
    const clientId = button.dataset.clientId;
    if (!clientId || !window.confirm('Disconnect this assistant from Acadmess?')) return;
    button.disabled = true;
    button.textContent = 'Disconnecting…';
    const response = await fetch('/api/oauth/connections/' + encodeURIComponent(clientId) + '/revoke', { method: 'POST' });
    if (response.ok) { location.reload(); return; }
    button.disabled = false;
    button.textContent = 'Disconnect';
    const statusNode = document.createElement('span');
    statusNode.className = 'connect-revoke-error';
    statusNode.textContent = await response.text();
    button.parentElement?.append(statusNode);
  });
});"""
    return _render_page(
        ctx,
        snap,
        title="Connect AI assistants",
        active_nav="connect",
        body_html=body_html,
        extra_script=connect_js,
    )


@router.get("/ui/settings", response_class=HTMLResponse)
def portal_settings_page(ctx: PortalUiDep) -> HTMLResponse:
    snap = load_portal_snapshot(ctx)
    ws = ctx.active_workspace
    quota_block = "<p style='color:var(--muted);'>Quota tracking enabled per workspace.</p>"
    if snap.quota is not None:
        q = snap.quota
        st_val = (
            f"{q.used_mb} MB / Unlimited"
            if q.max_storage_bytes <= 0
            else f"{q.used_mb} / {q.max_mb:g} MB"
        )
        st_sub = "Unlimited storage" if q.max_storage_bytes <= 0 else f"{q.percent_used}% Storage used"
        doc_val = (
            f"{q.used_documents} / Unlimited"
            if q.max_documents <= 0
            else f"{q.used_documents} / {q.max_documents}"
        )
        pg_val = (
            f"{q.used_pages} / Unlimited"
            if q.max_pages <= 0
            else f"{q.used_pages} / {q.max_pages}"
        )
        quota_block = f"""
<div class="kpi-strip" style="grid-template-columns:repeat(3,1fr);margin-bottom:0;">
  <div class="kpi-cell">
    <div><div class="kpi-val">{st_val}</div>
    <div class="kpi-sub">{st_sub}</div></div>
  </div>
  <div class="kpi-cell">
    <div><div class="kpi-val">{doc_val}</div>
    <div class="kpi-sub">Documents used</div></div>
  </div>
  <div class="kpi-cell">
    <div><div class="kpi-val">{pg_val}</div>
    <div class="kpi-sub">Pages indexed</div></div>
  </div>
</div>"""

    join_btn = (
        '<button type="button" class="btn btn-outline" '
        'onclick="openModal(\'join-invite-modal\')">Join University Workspace</button>'
        if ctx.user is not None
        else ""
    )
    logout_href = "/logout" if ctx.memberships else "/admin/logout"

    body_html = f"""
<div class="hero-row">
  <div>
    <h1 class="hero-title">Workspace &amp; Account Settings</h1>
    <p class="hero-sub">Review storage quotas, active memberships, and session controls.</p>
  </div>
  <div class="cta-row">
    {join_btn}
    <a class="btn btn-outline" style="color:var(--danger);" href="{logout_href}">Sign out</a>
  </div>
</div>
<div class="card card-pad">
  <h2 class="section-title" style="margin-bottom:10px;">Active Workspace</h2>
  <div style="display:flex;gap:14px;flex-wrap:wrap;margin-bottom:16px;">
    <div><span style="color:var(--muted);font-size:0.82rem;">Workspace</span><br />
      <strong>{esc(ws.name if ws else 'Default Admin')}</strong></div>
    <div><span style="color:var(--muted);font-size:0.82rem;">Type</span><br />
      <span class="badge type">{esc(ws.kind.title() if ws else 'Legacy')}</span></div>
    <div><span style="color:var(--muted);font-size:0.82rem;">Your Role</span><br />
      <span class="badge">{esc(ctx.role)}</span></div>
    <div><span style="color:var(--muted);font-size:0.82rem;">Account</span><br />
      <strong>{esc(ctx.user.email if ctx.user else 'Static Bearer Admin')}</strong></div>
  </div>
  {quota_block}
</div>
"""
    return _render_page(ctx, snap, title="Settings", active_nav="settings", body_html=body_html)


@router.get("/ui/curriculum", response_class=HTMLResponse)
def portal_curriculum_page(ctx: PortalUiDep) -> HTMLResponse:
    if ctx.active_workspace is not None and ctx.active_workspace.kind != "university":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Semester curriculum is only available in University Workspaces.",
        )
    snap = load_portal_snapshot(ctx)
    is_admin = ctx.can_manage_university_admin

    form_html = ""
    if is_admin:
        ro_attr = "readonly" if snap.uni_readonly else ""
        form_html = f"""
<div class="card card-pad">
  <h2 class="section-title" style="margin-bottom:12px;">Assign Subject to Semester</h2>
  <form id="curriculum-form" class="grid-2">
    <div>
      <label class="form-label">University</label>
      <input class="form-input" name="university" value="{esc(snap.default_uni)}"
        {ro_attr} required />
      <label class="form-label">Program / Degree</label>
      <input class="form-input" name="program" placeholder="BTech CSE" required />
      <label class="form-label">Semester (1-8)</label>
      <input class="form-input" type="number" name="semester" min="1" max="8" value="5" required />
    </div>
    <div>
      <label class="form-label">Subject</label>
      <select class="form-select" name="subject_code" id="curriculum-subject-select" required>
        {snap.subject_options_html}
      </select>
      <label class="form-label">Elective Group (optional)</label>
      <input class="form-input" name="elective_group" placeholder="AI Track" />
      <label class="form-label" style="display:flex;align-items:center;gap:8px;margin-top:12px;">
        <input type="checkbox" name="is_elective" value="true" />
        Mark as Elective Course
      </label>
      <div style="margin-top:14px;">
        <button type="submit" class="btn btn-primary">Assign to Semester</button>
        <span id="curriculum-status" class="status-msg"></span>
      </div>
    </div>
  </form>
</div>"""

    rows = "".join(
        f"<tr>"
        f"<td>{esc(o.program)}</td>"
        f"<td><strong>Sem {o.semester}</strong></td>"
        f"<td><strong>{esc(o.subject.code)}</strong> &mdash; {esc(o.subject.name)}</td>"
        f"<td>"
        + (
            f"<span class='badge type'>Elective"
            f"{f' ({esc(o.elective_group)})' if o.elective_group else ''}</span>"
            if o.is_elective
            else "<span class='badge'>Core</span>"
        )
        + "</td>"
        "<td style='text-align:right;'>"
        + (
            f"<button type='button' class='btn btn-outline btn-sm' "
            f"onclick=\"toggleOfferingElective('{o.id}', "
            f"{'false' if o.is_elective else 'true'})\">"
            f"{'Make Core' if o.is_elective else 'Make Elective'}</button> "
            f"<button type='button' class='btn btn-danger btn-sm' "
            f"data-offering-id='{o.id}' "
            f"data-subject-code='{esc(o.subject.code)}' "
            f"data-semester='{o.semester}' "
            f"onclick='removeOfferingFromEl(this)'>"
            f"Remove</button>"
            if is_admin
            else "<span class='badge'>Read-only</span>"
        )
        + "</td></tr>"
        for o in snap.offerings
    ) or (
        "<tr><td colspan='5' style='text-align:center;color:var(--muted);padding:24px;'>"
        "No semester offerings assigned yet.</td></tr>"
    )

    body_html = f"""
<div class="hero-row">
  <div>
    <h1 class="hero-title">Semester Curriculum &amp; Electives</h1>
    <p class="hero-sub">Control which core and elective subjects are visible per semester.</p>
  </div>
</div>
{form_html}
<div class="card" style="overflow-x:auto;">
  <table class="data-table">
    <thead><tr><th>Program</th><th>Semester</th><th>Subject</th><th>Type</th><th></th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</div>
"""
    curr_js = """
document.getElementById('curriculum-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const st = document.getElementById('curriculum-status');
  const fd = new FormData(e.target);
  const res = await fetch('/api/curriculum', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      university: fd.get('university'),
      program: fd.get('program'),
      semester: Number(fd.get('semester')),
      subject_code: fd.get('subject_code'),
      is_elective: fd.get('is_elective') === 'true',
      elective_group: fd.get('elective_group') || null
    })
  });
  if (res.ok) location.reload();
  else { st.classList.add('err'); st.textContent = await res.text(); }
});
async function toggleOfferingElective(id, nextElective) {
  const res = await fetch('/api/curriculum/' + id, {
    method: 'PATCH',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ is_elective: nextElective })
  });
  if (res.ok) location.reload();
  else alert(await res.text());
}
function removeOfferingFromEl(el) {
  if (!el) return;
  removeOffering(
    el.dataset.offeringId || '',
    el.dataset.subjectCode || '',
    el.dataset.semester || ''
  );
}
async function removeOffering(id, code, sem) {
  if (!confirm('Remove ' + code + ' from Sem ' + sem + '?')) return;
  const res = await fetch('/api/curriculum/' + id, { method: 'DELETE' });
  if (res.ok) location.reload();
  else alert(await res.text());
}"""
    return _render_page(
        ctx,
        snap,
        title="Semester Curriculum",
        active_nav="curriculum",
        body_html=body_html,
        extra_script=curr_js,
    )


@router.get("/ui/members", response_class=HTMLResponse)
def portal_members_page(ctx: PortalUiDep) -> HTMLResponse:
    if (
        ctx.active_workspace is None
        or ctx.active_workspace.kind != "university"
        or ctx.role != "admin"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="University Workspace admin privileges required.",
        )
    snap = load_portal_snapshot(ctx, include_uni_admin_lists=True)
    ws_id = ctx.active_workspace.id

    member_rows = "".join(
        f"<tr><td>{esc(u.full_name)}</td><td>{esc(u.email)}</td>"
        f"<td><span class='badge type'>{esc(m.role)}</span></td>"
        f"<td>{esc(m.program or '—')}</td>"
        f"<td>{f'Sem {m.current_semester}' if m.current_semester else '—'}</td>"
        f"<td><span class='badge'>{esc(m.status)}</span></td></tr>"
        for m, u in snap.members
    ) or "<tr><td colspan='6'>No members yet.</td></tr>"

    inst_rows = "".join(
        f"<tr><td><strong>{esc(s.code)}</strong> &mdash; {esc(s.name)}</td>"
        f"<td>{esc(u.full_name)} ({esc(u.email)})</td>"
        f"<td style='text-align:right;'><button type='button' class='btn btn-danger btn-sm' "
        f"onclick=\"unassignInstructor('{ws_id}', '{s.id}', '{u.id}')\">Remove</button></td></tr>"
        for _si, s, u in snap.instructors
    ) or "<tr><td colspan='3'>No subject instructors assigned yet.</td></tr>"

    body_html = f"""
<div class="hero-row">
  <div>
    <h1 class="hero-title">Members &amp; Teachers</h1>
    <p class="hero-sub">
      Approve university faculty, assign instructors to subjects, and view enrollments.
    </p>
  </div>
</div>
<div class="grid-2">
  <div class="card card-pad">
    <h2 class="section-title" style="margin-bottom:8px;">Add / Approve Teacher or Student</h2>
    <form id="member-form">
      <label class="form-label">Email</label>
      <input class="form-input" type="email" name="email" placeholder="prof@uni.edu" required />
      <label class="form-label">Full Name</label>
      <input class="form-input" name="full_name" placeholder="Dr. Maya Rao" />
      <label class="form-label">Password (required for new accounts, min 8 chars)</label>
      <input class="form-input" type="password" name="password" minlength="8"
        placeholder="Leave blank if user exists" />
      <label class="form-label">Role</label>
      <select class="form-select" name="role">
        <option value="teacher">Teacher (Approved Faculty)</option>
        <option value="student">Student</option>
        <option value="admin">University Admin</option>
      </select>
      <div class="grid-2">
        <div>
          <label class="form-label">Program (optional)</label>
          <input class="form-input" name="program" placeholder="BTech CSE" />
        </div>
        <div>
          <label class="form-label">Semester (1-8)</label>
          <input class="form-input" type="number" name="current_semester" min="1" max="8" />
        </div>
      </div>
      <div style="margin-top:14px;">
        <button type="submit" class="btn btn-primary">Add / Update Member</button>
        <span id="member-status" class="status-msg"></span>
      </div>
    </form>
  </div>
  <div class="card card-pad">
    <h2 class="section-title" style="margin-bottom:8px;">Assign Teacher to Subject</h2>
    <form id="instructor-form">
      <label class="form-label">Subject</label>
      <select class="form-select" name="subject_code" required>{snap.subject_options_html}</select>
      <label class="form-label">Approved Teacher Email</label>
      <input class="form-input" type="email" name="email" placeholder="prof@uni.edu" required />
      <div style="margin-top:14px;">
        <button type="submit" class="btn btn-primary">Assign Instructor</button>
        <span id="instructor-status" class="status-msg"></span>
      </div>
    </form>
    <h3 class="section-title" style="margin:20px 0 10px;font-size:0.95rem;">Subject Instructors</h3>
    <table class="data-table">
      <thead><tr><th>Subject</th><th>Instructor</th><th></th></tr></thead>
      <tbody>{inst_rows}</tbody>
    </table>
  </div>
</div>
<div class="card" style="overflow-x:auto;">
  <div style="padding:14px 16px;border-bottom:1px solid var(--border);font-weight:700;">
    Workspace Members ({len(snap.members)})
  </div>
  <table class="data-table">
    <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Program</th><th>Semester</th><th>Status</th></tr></thead>
    <tbody>{member_rows}</tbody>
  </table>
</div>
"""
    mem_js = """
document.getElementById('member-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const st = document.getElementById('member-status');
  const fd = new FormData(e.target);
  const sem = fd.get('current_semester');
  const res = await fetch('/api/workspaces/' + ACTIVE_WS_ID + '/members', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      email: fd.get('email'),
      full_name: fd.get('full_name') || '',
      password: fd.get('password') || null,
      role: fd.get('role'),
      program: fd.get('program') || null,
      current_semester: sem ? Number(sem) : null
    })
  });
  if (res.ok) location.reload();
  else { st.classList.add('err'); st.textContent = await res.text(); }
});
document.getElementById('instructor-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const st = document.getElementById('instructor-status');
  const fd = new FormData(e.target);
  const res = await fetch('/api/workspaces/' + ACTIVE_WS_ID + '/instructors', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ subject_code: fd.get('subject_code'), email: fd.get('email') })
  });
  if (res.ok) location.reload();
  else { st.classList.add('err'); st.textContent = await res.text(); }
});
async function unassignInstructor(wsId, subjId, userId) {
  const res = await fetch('/api/workspaces/' + wsId + '/instructors/' + subjId + '/' + userId, {
    method: 'DELETE'
  });
  if (res.ok) location.reload();
  else alert(await res.text());
}"""
    return _render_page(
        ctx,
        snap,
        title="Members & Teachers",
        active_nav="members",
        body_html=body_html,
        extra_script=mem_js,
    )


@router.get("/ui/invites", response_class=HTMLResponse)
def portal_invites_page(ctx: PortalUiDep) -> HTMLResponse:
    if (
        ctx.active_workspace is None
        or ctx.active_workspace.kind != "university"
        or ctx.role != "admin"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="University Workspace admin privileges required.",
        )
    snap = load_portal_snapshot(ctx, include_uni_admin_lists=True)
    ws_id = ctx.active_workspace.id

    invite_rows = "".join(
        f"<tr>"
        f"<td><code>{esc(inv.code)}</code></td>"
        f"<td>{esc(inv.program)}</td>"
        f"<td>Sem {inv.semester}</td>"
        f"<td>{inv.used_count} / {esc(inv.max_uses if inv.max_uses is not None else '∞')}</td>"
        f"<td><span class='badge {'pub' if inv.is_active else 'draft'}'>"
        f"{'Active' if inv.is_active else 'Revoked'}</span></td>"
        f"<td style='text-align:right;'>"
        + (
            f"<button type='button' class='btn btn-danger btn-sm' "
            f"onclick=\"revokeInvite('{ws_id}', '{inv.id}')\">Revoke</button>"
            if inv.is_active
            else "—"
        )
        + "</td></tr>"
        for inv in snap.invites
    ) or "<tr><td colspan='6'>No invite codes generated yet.</td></tr>"

    body_html = f"""
<div class="hero-row">
  <div>
    <h1 class="hero-title">Student Invite Codes</h1>
    <p class="hero-sub">Generate semester-scoped codes so students can self-join during /signup.</p>
  </div>
</div>
<div class="card card-pad">
  <h2 class="section-title" style="margin-bottom:10px;">Generate Student Invite Code</h2>
  <form id="invite-form" class="grid-2">
    <div>
      <label class="form-label">Program / Degree</label>
      <input class="form-input" name="program" placeholder="BTech CSE" required />
      <label class="form-label">Semester (1-8)</label>
      <input class="form-input" type="number" name="semester" min="1" max="8" value="5" required />
    </div>
    <div>
      <label class="form-label">Custom Code (optional)</label>
      <input class="form-input" name="code" placeholder="Auto-generated if blank" />
      <label class="form-label">Max Uses (optional)</label>
      <input class="form-input" type="number" name="max_uses" min="1" placeholder="Unlimited" />
      <div style="margin-top:14px;">
        <button type="submit" class="btn btn-primary">Create Invite Code</button>
        <span id="invite-status" class="status-msg"></span>
      </div>
    </div>
  </form>
</div>
<div class="card" style="overflow-x:auto;">
  <table class="data-table">
    <thead><tr><th>Code</th><th>Program</th><th>Semester</th><th>Uses</th><th>Status</th><th></th></tr></thead>
    <tbody>{invite_rows}</tbody>
  </table>
</div>
"""
    inv_js = """
document.getElementById('invite-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const st = document.getElementById('invite-status');
  const fd = new FormData(e.target);
  const maxUses = fd.get('max_uses');
  const res = await fetch('/api/workspaces/' + ACTIVE_WS_ID + '/invites', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      program: fd.get('program'),
      semester: Number(fd.get('semester')),
      code: fd.get('code') || null,
      max_uses: maxUses ? Number(maxUses) : null
    })
  });
  if (res.ok) location.reload();
  else { st.classList.add('err'); st.textContent = await res.text(); }
});
async function revokeInvite(wsId, inviteId) {
  const res = await fetch('/api/workspaces/' + wsId + '/invites/' + inviteId, {
    method: 'DELETE'
  });
  if (res.ok) location.reload();
  else alert(await res.text());
}"""
    return _render_page(
        ctx,
        snap,
        title="Student Invite Codes",
        active_nav="invites",
        body_html=body_html,
        extra_script=inv_js,
    )
