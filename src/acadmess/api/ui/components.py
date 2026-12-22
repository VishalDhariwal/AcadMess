"""Reusable SaaS App Shell components: Sidebar, Topbar, Modals, and shared UI scripts."""

# HTML and JavaScript templates are intentionally kept as readable markup.
# ruff: noqa: E501

import html

from acadmess.api.deps import PortalContext
from acadmess.api.ui.icons import (
    brand_logo_data_uri,
    icon_bell,
    icon_book,
    icon_brand_logo,
    icon_database,
    icon_file,
    icon_home,
    icon_layers,
    icon_link,
    icon_menu,
    icon_search,
    icon_settings,
    icon_ticket,
    icon_upload,
    icon_users,
)
from acadmess.api.ui.security import json_for_html_script
from acadmess.api.ui.styles import UI_CSS
from acadmess.services.workspaces import QuotaUsage


def esc(val: object) -> str:
    return html.escape("" if val is None else str(val))


def _nav_link(href: str, icon_svg: str, label: str, key: str, active_nav: str) -> str:
    is_active = active_nav == key
    cls = "nav-link active" if is_active else "nav-link"
    current = ' aria-current="page"' if is_active else ""
    return f'<a class="{cls}" href="{esc(href)}"{current}>{icon_svg}<span>{esc(label)}</span></a>'


def render_sidebar(
    ctx: PortalContext,
    *,
    active_nav: str,
    quota: QuotaUsage | None,
) -> str:
    active_ws = ctx.active_workspace
    is_university_ws = active_ws is not None and active_ws.kind == "university"
    is_uni_admin = (active_ws is None) or (is_university_ws and ctx.role == "admin")

    if ctx.container.settings.deployment_mode == "local":
        primary_nav = "".join(
            [
                _nav_link("/app", icon_home(), "Dashboard", "dashboard", active_nav),
                _nav_link("/ui/subjects", icon_book(), "Subjects", "subjects", active_nav),
                _nav_link("/ui/materials", icon_file(), "Materials", "materials", active_nav),
                _nav_link("/ui/connect", icon_link(), "Integrations", "connect", active_nav),
            ]
        )
        return f"""
<aside class="sidebar" id="app-sidebar">
  <div><a class="brand-row" href="/app"><span class="brand-mark">{icon_brand_logo(26)}</span><span>Acadmess</span></a>
    <div class="nav-section-lbl">Personal Workspace</div>
    <nav class="nav-list" aria-label="Local Navigation">{primary_nav}</nav>
  </div>
</aside>"""

    primary_nav = "".join(
        [
            _nav_link("/app", icon_home(), "Dashboard", "dashboard", active_nav),
            _nav_link("/ui/subjects", icon_book(), "Subjects", "subjects", active_nav),
            _nav_link("/ui/materials", icon_file(), "Materials", "materials", active_nav),
            _nav_link("/ui/groups", icon_users(), "Study Groups", "groups", active_nav),
            _nav_link("/ui/connect", icon_link(), "LLM Connection", "connect", active_nav),
            _nav_link("/ui/settings", icon_settings(), "Settings", "settings", active_nav),
        ]
    )

    groups_nav = ""
    if ctx.user is not None:
        with ctx.container.session_provider() as session:
            user_groups = ctx.container.group_service.list_user_groups(session, ctx.user.id)
        if user_groups:
            group_links = "".join(
                _nav_link(f"/ui/groups/{g.id}", icon_users(), g.name, f"group-{g.id}", active_nav)
                for g, _m in user_groups
            )
            groups_nav = (
                '<div class="nav-section-lbl">My Groups</div>'
                f'<nav class="nav-list" aria-label="My Study Groups">{group_links}</nav>'
            )

    uni_nav = ""
    if is_university_ws or active_ws is None:
        uni_links = [
            _nav_link(
                "/ui/curriculum",
                icon_layers(),
                "Semester Curriculum",
                "curriculum",
                active_nav,
            )
        ]
        if is_uni_admin and is_university_ws:
            uni_links.append(
                _nav_link(
                    "/ui/members", icon_users(), "Members & Teachers", "members", active_nav
                )
            )
            uni_links.append(
                _nav_link(
                    "/ui/invites", icon_ticket(), "Student Invite Codes", "invites", active_nav
                )
            )
        uni_nav = (
            '<div class="nav-section-lbl">University</div>'
            f'<nav class="nav-list" aria-label="University Navigation">{"".join(uni_links)}</nav>'
        )

    storage_card = ""
    if quota is not None:
        is_unlimited = quota.max_storage_bytes <= 0
        fill_color = "#dc2626" if (not is_unlimited and quota.percent_used >= 90) else "#2563eb"
        meta_txt = (
            f"{quota.used_mb} MB used &middot; Unlimited"
            if is_unlimited
            else f"{quota.used_mb} MB of {quota.max_mb:g} MB used &middot; {quota.percent_used}%"
        )
        storage_card = f"""
<div class="storage-box">
  <div class="storage-title">Storage</div>
  <div class="storage-meta">
    {meta_txt}
  </div>
  <div class="progress-track">
    <div class="progress-fill" style="width:{quota.percent_used}%;background:{fill_color};"></div>
  </div>
  <a class="storage-manage" href="/ui/settings">Manage</a>
</div>"""

    return f"""
<aside class="sidebar" id="app-sidebar">
  <div>
    <a class="brand-row" href="/app">
      <span class="brand-mark">{icon_brand_logo(26)}</span>
      <span>Acadmess</span>
    </a>
    <nav class="nav-list" aria-label="Primary Navigation">
      {primary_nav}
    </nav>
    {groups_nav}
    {uni_nav}
  </div>
  {storage_card}
</aside>"""


def render_topbar(ctx: PortalContext, *, search_query: str = "") -> str:
    if ctx.container.settings.deployment_mode == "local":
        return f"""
<header class="topbar"><div class="topbar-left">
  <button type="button" class="mobile-menu-btn" onclick="toggleSidebar()" aria-label="Open menu">{icon_menu()}</button>
  <div class="search-shell"><span class="search-ico">{icon_search(15)}</span>
    <input id="global-search-input" type="search" value="{esc(search_query)}" placeholder="Search subjects, materials..." autocomplete="off" />
  </div></div><div class="topbar-right"><a class="btn btn-primary" href="/ui/connect">Integrations</a></div></header>"""

    display_name = "Admin"
    email = ""
    if ctx.user is not None:
        display_name = ctx.user.full_name.strip() or ctx.user.email.split("@")[0]
        email = ctx.user.email
    initial = esc((display_name[:1] or "A").upper())
    logout_href = "/logout" if ctx.memberships else "/admin/logout"
    show_logout = ctx.container.settings.org_mode or ctx.user is not None

    join_item = (
        '<button type="button" class="popover-item" '
        'onclick="openModal(\'create-group-modal\')">+ Create Study Group...</button>'
        '<button type="button" class="popover-item" '
        'onclick="openModal(\'join-invite-modal\')">Join Group / University...</button>'
        if ctx.user is not None
        else ""
    )
    logout_item = (
        f'<a class="popover-item danger" href="{logout_href}">Sign out</a>'
        if show_logout
        else ""
    )

    return f"""
<header class="topbar">
  <div class="topbar-left">
    <button type="button" class="mobile-menu-btn" onclick="toggleSidebar()"
      aria-label="Open menu">{icon_menu()}</button>
    <div class="search-shell">
      <span class="search-ico">{icon_search(15)}</span>
      <input id="global-search-input" type="search" value="{esc(search_query)}"
        placeholder="Search subjects, materials..." autocomplete="off" />
      <span class="kbd-hint">&#8984;K</span>
    </div>
  </div>
  <div class="topbar-right">
    <button type="button" class="icon-btn" id="jobs-bell-btn"
      aria-label="Ingestion activity" onclick="togglePopover('jobs-popover')">
      {icon_bell(18)}
      <span class="notif-dot" id="jobs-notif-dot"></span>
    </button>
    <div class="popover" id="jobs-popover" style="right:48px;width:320px;">
      <div class="popover-hdr">Background Ingestion Jobs</div>
      <div id="jobs-popover-body" style="padding:8px 10px;font-size:0.82rem;color:var(--muted);">
        Loading recent jobs...
      </div>
    </div>

    <details class="account-menu">
      <summary class="user-trigger">
      <span class="avatar">{initial}</span>
      <span>{esc(display_name)}</span>
      <span style="color:var(--muted);font-size:0.75rem;">&#9662;</span>
      </summary>
    <div class="popover" id="user-popover" aria-label="Account menu">
      <div class="popover-hdr">
        <div style="color:var(--text);font-size:0.84rem;">{esc(display_name)}</div>
        <div style="font-weight:500;">{esc(email or 'Local Admin')} &middot; {esc(ctx.role)}</div>
      </div>
      {join_item}
      <a class="popover-item" href="/ui/connect">Connect ChatGPT / Claude</a>
      <a class="popover-item" href="/ui/settings">Workspace Settings</a>
      {logout_item}
    </div>
    </details>
  </div>
</header>"""


def render_modals(
    ctx: PortalContext,
    *,
    subject_options_html: str,
    default_uni: str,
    uni_readonly: bool,
) -> str:
    upload_modal = ""
    if ctx.can_edit_courses:
        upload_add_subject = (
            '<button type="button" class="btn btn-outline btn-sm" '
            'onclick="openModal(\'subject-modal\')">+ Subject</button>'
            if ctx.can_create_subject
            else ""
        )
        upload_modal = f"""
<div class="modal-backdrop" id="upload-modal">
  <div class="modal-card">
    <div class="modal-hdr">
      <h2 class="modal-title">Upload Material</h2>
      <button type="button" class="icon-btn" onclick="closeModal('upload-modal')">&times;</button>
    </div>
    <form id="modal-upload-form">
      <div class="dropzone" id="upload-dropzone">
        <input id="modal-upload-file" type="file" name="file" accept=".pdf,.pptx,.docx"
          multiple required />
        <div style="color:var(--accent);margin-bottom:6px;">{icon_upload(24)}</div>
        <div style="font-weight:600;font-size:0.9rem;">
          Click or drag &amp; drop PDF, PPTX, or DOCX files here
        </div>
        <div id="dropzone-file-label"
          style="font-size:0.8rem;color:var(--muted);margin-top:4px;">
          Max {ctx.container.settings.max_upload_mb} MB per file &middot;
          Select multiple files &middot; Starts as Draft
        </div>
      </div>
      <div class="grid-2" style="margin-top:8px;">
        <div>
          <label class="form-label">Subject</label>
          <div style="display:flex;align-items:center;gap:8px;">
            <select class="form-select" name="subject_code" id="modal-upload-subject"
              style="min-width:0;flex:1;" required>
              {subject_options_html}
            </select>
            {upload_add_subject}
          </div>
        </div>
        <div>
          <label class="form-label">Unit (optional)</label>
          <select class="form-select" name="unit_order" id="modal-upload-unit">
            <option value="">(No Unit)</option>
          </select>
        </div>
      </div>
      <div class="grid-2">
        <div>
          <label class="form-label">Document Type</label>
          <select class="form-select" name="doc_type">
            <option value="slides">slides</option>
            <option value="textbook">textbook</option>
            <option value="notes">notes</option>
            <option value="lab">lab</option>
            <option value="paper">paper</option>
          </select>
        </div>
        <div>
          <label class="form-label">Order</label>
          <input class="form-input" type="number" name="doc_order" value="1" min="0" />
        </div>
      </div>
      <label class="form-label" style="display:flex;align-items:center;gap:8px;margin-top:12px;">
        <input type="checkbox" id="toggle-new-version" />
        Upload as a new version of an existing document
      </label>
      <div id="modal-parent-wrap" style="display:none;">
        <label class="form-label">Existing Document</label>
        <select class="form-select" name="parent_document_id" id="modal-upload-parent">
          <option value="">Select existing document...</option>
        </select>
      </div>
      <label class="form-label" style="display:flex;align-items:center;gap:8px;margin-top:10px;">
        <input type="checkbox" id="modal-upload-publish" name="is_published" value="true" />
        Publish immediately (unchecked = staged as Draft for review)
      </label>
      <label class="form-label" style="display:flex;align-items:center;gap:8px;margin-top:8px;">
        <input type="checkbox" id="modal-upload-text-only" name="text_only" value="true" />
        Text only (skip images &amp; OCR for faster processing)
      </label>
      <label class="form-label" style="display:flex;align-items:center;gap:8px;margin-top:8px;">
        <input type="checkbox" id="modal-upload-deep" name="deep_extraction" value="true" />
        Deep understanding extraction (tables, layout &amp; equations &mdash; slower)
      </label>
      <div id="modal-upload-queue"
        style="display:none;margin-top:12px;max-height:190px;overflow-y:auto;
               border:1px solid var(--border);border-radius:10px;padding:8px 10px;
               background:var(--bg-soft,#f8fafc);font-size:0.82rem;"></div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-top:16px;">
        <button type="submit" id="modal-upload-submit"
          class="btn btn-primary">Upload &amp; Process</button>
        <button type="button" id="modal-upload-cancel" class="btn btn-outline"
          onclick="closeModal('upload-modal')">Cancel</button>
        <button type="button" id="modal-upload-refresh" class="btn btn-outline"
          style="display:none;" onclick="location.reload()">Refresh Page</button>
        <span id="modal-upload-status" class="status-msg"></span>
      </div>
    </form>
  </div>
</div>"""

    subject_modal = ""
    if ctx.can_create_subject:
        ro_attr = "readonly" if uni_readonly else ""
        subject_modal = f"""
<div class="modal-backdrop" id="subject-modal">
  <div class="modal-card" style="max-width:460px;">
    <div class="modal-hdr">
      <h2 class="modal-title">Add Subject</h2>
      <button type="button" class="icon-btn" onclick="closeModal('subject-modal')">&times;</button>
    </div>
    <form id="modal-subject-form">
      <label class="form-label">Workspace / University</label>
      <input class="form-input" name="university" value="{esc(default_uni)}" {ro_attr} required />
      <label class="form-label">Subject Code</label>
      <input class="form-input" name="code" placeholder="CSET334" required />
      <label class="form-label">Course Name</label>
      <input class="form-input" name="name" placeholder="Application Of AI" required />
      <label class="form-label">Term (optional)</label>
      <input class="form-input" name="term" placeholder="Odd Semester 2026" />
      <div style="display:flex;align-items:center;gap:10px;margin-top:16px;">
        <button type="submit" class="btn btn-primary">Create Subject</button>
        <button type="button" class="btn btn-outline"
          onclick="closeModal('subject-modal')">Cancel</button>
        <span id="modal-subject-status" class="status-msg"></span>
      </div>
    </form>
  </div>
</div>"""

    join_modal = ""
    if ctx.user is not None:
        join_modal = """
<div class="modal-backdrop" id="create-group-modal">
  <div class="modal-card" style="max-width:440px;">
    <div class="modal-hdr">
      <h2 class="modal-title">Create Study Group</h2>
      <button type="button" class="icon-btn"
        onclick="closeModal('create-group-modal')">&times;</button>
    </div>
    <p style="margin:0 0 12px;font-size:0.86rem;color:var(--muted);">
      Create a Study Group inside your Personal Account with a 24-hour rotating invite code.
      Members share only items from their Personal Library.
    </p>
    <form id="modal-group-form">
      <label class="form-label">Group Name</label>
      <input class="form-input" name="name"
        placeholder="e.g. Sem 5 Algorithms Prep" minlength="2" maxlength="120" required />
      <label class="form-label" style="display:flex;align-items:center;gap:8px;margin-top:12px;">
        <input type="checkbox" name="is_discoverable" checked />
        Discoverable in Study Group search
      </label>
      <label class="form-label" style="display:flex;align-items:center;gap:8px;margin-top:8px;">
        <input type="checkbox" name="is_public" />
        Public group (anyone can join directly without code/approval)
      </label>
      <label class="form-label" style="display:flex;align-items:center;gap:8px;margin-top:8px;">
        <input type="checkbox" name="require_publish_approval" />
        Require leader confirmation before members&apos; notes go Published
      </label>
      <div style="display:flex;align-items:center;gap:10px;margin-top:16px;">
        <button type="submit" class="btn btn-primary">Create Group</button>
        <button type="button" class="btn btn-outline"
          onclick="closeModal('create-group-modal')">Cancel</button>
        <span id="modal-group-status" class="status-msg"></span>
      </div>
    </form>
  </div>
</div>
<div class="modal-backdrop" id="join-invite-modal">
  <div class="modal-card" style="max-width:440px;">
    <div class="modal-hdr">
      <h2 class="modal-title">Join Study Group or University</h2>
      <button type="button" class="icon-btn"
        onclick="closeModal('join-invite-modal')">&times;</button>
    </div>
    <p style="margin:0 0 12px;font-size:0.86rem;color:var(--muted);">
      Enter a 24-hour Study Group code (<code>GRP-...</code>) or a University student invite code.
    </p>
    <form id="modal-join-form">
      <label class="form-label">Invite Code</label>
      <input class="form-input" name="code" placeholder="e.g. GRP-A1B2C3D4" required />
      <div style="display:flex;align-items:center;gap:10px;margin-top:16px;">
        <button type="submit" class="btn btn-primary">Join Workspace</button>
        <button type="button" class="btn btn-outline"
          onclick="closeModal('join-invite-modal')">Cancel</button>
        <span id="modal-join-status" class="status-msg"></span>
      </div>
    </form>
  </div>
</div>
<div class="modal-backdrop" id="share-personal-modal">
  <div class="modal-card share-personal-dialog" role="dialog" aria-modal="true" aria-labelledby="share-personal-title">
    <div class="modal-hdr">
      <h2 class="modal-title" id="share-personal-title">Add from Personal Library</h2>
      <button type="button" class="icon-btn"
        aria-label="Close dialog" onclick="closeModal('share-personal-modal')">&times;</button>
    </div>
    <p class="share-personal-intro">Choose a whole subject or expand it to select individual files.</p>
    <p class="share-personal-privacy"><span aria-hidden="true">&#128274;</span><span>Only the selected documents will be shared. Your remaining personal materials stay private.</span></p>
    <label class="share-personal-search" for="share-personal-search">
      {icon_search(16)}
      <input class="form-input" id="share-personal-search" type="search" placeholder="Search subjects or files" autocomplete="off" />
    </label>
    <form id="modal-share-personal-form">
      <div id="share-personal-list" class="share-personal-list" aria-live="polite">
        Loading your personal subjects...
      </div>
      <p class="share-approval-note" id="share-approval-note"></p>
      <div class="share-personal-actions">
        <button type="submit" class="btn btn-primary">Share selected materials</button>
        <button type="button" class="btn btn-outline"
          onclick="closeModal('share-personal-modal')">Cancel</button>
        <span id="modal-share-status" class="status-msg" role="status" aria-live="polite"></span>
      </div>
    </form>
  </div>
</div>"""

    return upload_modal + subject_modal + join_modal


def render_app_shell(
    ctx: PortalContext,
    *,
    title: str,
    active_nav: str,
    body_html: str,
    quota: QuotaUsage | None = None,
    units_map: dict[str, list[dict[str, object]]] | None = None,
    doc_versions: list[dict[str, str]] | None = None,
    subject_options_html: str = "",
    default_uni: str = "Default",
    uni_readonly: bool = False,
    search_query: str = "",
    extra_script: str = "",
) -> str:
    sidebar_html = render_sidebar(ctx, active_nav=active_nav, quota=quota)
    topbar_html = render_topbar(ctx, search_query=search_query)
    modals_html = render_modals(
        ctx,
        subject_options_html=subject_options_html,
        default_uni=default_uni,
        uni_readonly=uni_readonly,
    )
    portal_json = json_for_html_script(
        {"units": units_map or {}, "documents": doc_versions or []}
    )
    ws_id_str = str(ctx.active_workspace_id) if ctx.active_workspace_id else ""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <link rel="icon" type="image/png" href="{brand_logo_data_uri()}" />
  <title>{esc(title)} — Acadmess</title>
  <style>{UI_CSS}</style>
</head>
<body>
  <div class="app-shell">
    {sidebar_html}
    <div class="main-col">
      {topbar_html}
      <main class="content-wrap">
        <div id="bg-jobs-banner" class="bg-jobs-banner" hidden aria-live="polite">
          <div class="bg-jobs-top">
            <span id="bg-jobs-title">Processing documents in background...</span>
            <button type="button" class="btn btn-outline btn-sm" id="bg-jobs-refresh" style="display:none;" onclick="location.reload()">Refresh</button>
          </div>
          <div id="bg-jobs-meta" class="bg-jobs-meta"></div>
          <div class="bg-jobs-track"><div id="bg-jobs-fill" class="bg-jobs-fill" style="width:12%;"></div></div>
        </div>
        {body_html}
      </main>
    </div>
  </div>
  {modals_html}
<script type="application/json" id="portal-ui-data">{portal_json}</script>
<script>
const PORTAL_UI_DATA = JSON.parse(document.getElementById('portal-ui-data')?.textContent || '{{}}');
const UNITS_BY_SUBJ = PORTAL_UI_DATA.units || {{}};
const DOC_VERSIONS = PORTAL_UI_DATA.documents || [];
const ACTIVE_WS_ID = {json_for_html_script(ws_id_str)};

function internalUuidPath(prefix, rawId) {{
  const id = String(rawId || '');
  if (!/^[0-9a-f]{{8}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{12}}$/i.test(id)) return null;
  return prefix + encodeURIComponent(id);
}}

function toggleSidebar() {{
  document.getElementById('app-sidebar')?.classList.toggle('open');
}}

function openModal(id) {{
  closeAllPopovers();
  const el = document.getElementById(id);
  if (el) el.classList.add('open');
}}

function closeModal(id) {{
  document.getElementById(id)?.classList.remove('open');
}}

function openUploadModalFromEl(el) {{
  if (!el) return;
  openUploadModal(
    el.dataset.subjectCode || '',
    el.dataset.university || '',
    el.dataset.parentDocId || ''
  );
}}
function openUploadModal(subjectCode, uni, parentDocId) {{
  openModal('upload-modal');
  const queueBox = document.getElementById('modal-upload-queue');
  const st = document.getElementById('modal-upload-status');
  const refreshBtn = document.getElementById('modal-upload-refresh');
  const submitBtn = document.getElementById('modal-upload-submit');
  const cancelBtn = document.getElementById('modal-upload-cancel');
  if (queueBox && (!submitBtn || !submitBtn.disabled)) {{
    queueBox.style.display = 'none';
    queueBox.replaceChildren();
    if (st) {{ st.textContent = ''; st.classList.remove('err'); }}
    if (refreshBtn) refreshBtn.style.display = 'none';
    if (cancelBtn) cancelBtn.textContent = 'Cancel';
  }}
  const sel = document.getElementById('modal-upload-subject');
  if (sel && subjectCode) {{
    for (const opt of sel.options) {{
      if (opt.value === subjectCode && (!uni || opt.dataset.uni === uni)) {{
        opt.selected = true;
        break;
      }}
    }}
    sel.dispatchEvent(new Event('change'));
  }}
  const toggleVer = document.getElementById('toggle-new-version');
  const parentSel = document.getElementById('modal-upload-parent');
  if (toggleVer && parentSel && parentDocId) {{
    toggleVer.checked = true;
    toggleVer.dispatchEvent(new Event('change'));
    parentSel.value = parentDocId;
  }} else if (toggleVer && toggleVer.checked) {{
    toggleVer.checked = false;
    toggleVer.dispatchEvent(new Event('change'));
  }}
}}

function closeAllPopovers() {{
  document.querySelectorAll('.popover.open, .row-menu-pop.open').forEach(p => {{
    p.classList.remove('open');
    p.setAttribute('aria-hidden', 'true');
  }});
  document.querySelectorAll('details.account-menu[open]').forEach(menu => menu.removeAttribute('open'));
  document.querySelectorAll('[aria-controls][aria-expanded="true"]').forEach(trigger => {{
    trigger.setAttribute('aria-expanded', 'false');
  }});
}}

function togglePopover(id) {{
  const target = document.getElementById(id);
  if (!target) return;
  const wasOpen = target.classList.contains('open');
  closeAllPopovers();
  if (!wasOpen) {{
    target.classList.add('open');
    target.setAttribute('aria-hidden', 'false');
    const trigger = document.querySelector('[aria-controls="' + id + '"]');
    if (trigger) trigger.setAttribute('aria-expanded', 'true');
    if (id === 'jobs-popover') loadRecentJobs();
  }}
}}

function toggleRowMenu(btn) {{
  const pop = btn.nextElementSibling;
  if (!pop) return;
  const wasOpen = pop.classList.contains('open');
  closeAllPopovers();
  if (!wasOpen) pop.classList.add('open');
}}

document.addEventListener('click', (e) => {{
  document.querySelectorAll('details.account-menu[open]').forEach(menu => {{
    if (!menu.contains(e.target)) menu.removeAttribute('open');
  }});
  if (!e.target.closest('.topbar-right') && !e.target.closest('.row-menu-wrap')) {{
    closeAllPopovers();
  }}
  if (e.target.classList.contains('modal-backdrop')) {{
    e.target.classList.remove('open');
  }}
}});

document.addEventListener('keydown', (e) => {{
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {{
    e.preventDefault();
    const inp = document.getElementById('global-search-input');
    if (inp) {{ inp.focus(); inp.select(); }}
  }} else if (e.key === 'Escape') {{
    closeAllPopovers();
    document.querySelectorAll('details.account-menu[open]').forEach(menu => menu.removeAttribute('open'));
    document.querySelectorAll('.modal-backdrop.open').forEach(m => m.classList.remove('open'));
  }}
}});

const globalSearch = document.getElementById('global-search-input');
if (globalSearch) {{
  globalSearch.addEventListener('input', () => {{
    if (typeof window.applyPageSearch === 'function') {{
      window.applyPageSearch(globalSearch.value.trim().toLowerCase());
    }}
  }});
  globalSearch.addEventListener('keydown', (e) => {{
    if (e.key === 'Enter' && typeof window.applyPageSearch !== 'function') {{
      const q = globalSearch.value.trim();
      window.location.href = '/ui/materials' + (q ? '?q=' + encodeURIComponent(q) : '');
    }}
  }});
}}

let _bgJobsTimer = null;
let _bgHadActiveJobs = false;
async function refreshBackgroundJobsBanner() {{
  const banner = document.getElementById('bg-jobs-banner');
  const titleEl = document.getElementById('bg-jobs-title');
  const metaEl = document.getElementById('bg-jobs-meta');
  const fillEl = document.getElementById('bg-jobs-fill');
  const refreshBtn = document.getElementById('bg-jobs-refresh');
  const dot = document.getElementById('jobs-notif-dot');
  if (!banner) return;
  try {{
    const res = await fetch('/api/jobs?limit=100');
    if (!res.ok) return;
    const jobs = await res.json();
    const active = jobs.filter((j) => j.status === 'queued' || j.status === 'running');
    if (dot) dot.classList.toggle('on', active.length > 0);
    if (active.length > 0) {{
      _bgHadActiveJobs = true;
      banner.hidden = false;
      banner.classList.remove('is-done');
      if (refreshBtn) refreshBtn.style.display = 'none';
      const totalPct = active.reduce((sum, j) => sum + Math.max(10, Number(j.progress_pct || 0)), 0);
      const avgPct = Math.min(96, Math.round(totalPct / active.length));
      if (titleEl) titleEl.textContent = 'Processing ' + active.length + ' document(s) in background...';
      if (metaEl) {{
        const displayJobs = active.slice().sort((a, b) => (a.status === 'running' ? 0 : 1) - (b.status === 'running' ? 0 : 1));
        metaEl.textContent = displayJobs.slice(0, 2).map((j) => (j.title || 'Document') + ' — ' + (j.stage || j.status) + ' (about ' + (j.progress_pct || 0) + '%)').join(' · ');
      }}
      if (fillEl) fillEl.style.width = avgPct + '%';
      if (!_bgJobsTimer) {{
        _bgJobsTimer = window.setInterval(refreshBackgroundJobsBanner, 2500);
      }}
    }} else {{
      if (_bgJobsTimer) {{
        window.clearInterval(_bgJobsTimer);
        _bgJobsTimer = null;
      }}
      if (_bgHadActiveJobs) {{
        _bgHadActiveJobs = false;
        banner.hidden = false;
        banner.classList.add('is-done');
        if (titleEl) titleEl.textContent = 'Background processing finished.';
        if (metaEl) metaEl.textContent = 'Refresh to see updated page counts and parsed status.';
        if (fillEl) fillEl.style.width = '100%';
        if (refreshBtn) refreshBtn.style.display = 'inline-flex';
      }} else {{
        banner.hidden = true;
      }}
    }}
  }} catch (err) {{}}
}}
document.addEventListener('DOMContentLoaded', () => {{ refreshBackgroundJobsBanner(); }});

async function loadRecentJobs() {{
  const body = document.getElementById('jobs-popover-body');
  const dot = document.getElementById('jobs-notif-dot');
  if (!body) return;
  const res = await fetch('/api/jobs?limit=6');
  if (!res.ok) {{ body.textContent = 'Could not load jobs.'; return; }}
  const jobs = await res.json();
  if (!jobs.length) {{
    body.textContent = 'No recent background jobs.';
    return;
  }}
  const hasRunning = jobs.some(j => j.status === 'queued' || j.status === 'running');
  if (dot) dot.classList.toggle('on', hasRunning);
  const fragment = document.createDocumentFragment();
  jobs.forEach(j => {{
    const row = document.createElement('div');
    row.style.cssText = 'padding:7px 2px;border-bottom:1px solid #f3f4f6;';
    const title = document.createElement('div');
    title.style.cssText = 'font-weight:600;color:var(--text);';
    const link = document.createElement('a');
    link.textContent = j.title || 'Document';
    const documentPath = internalUuidPath('/ui/documents/', j.document_id);
    if (documentPath) {{
      link.href = documentPath;
    }} else {{
      link.removeAttribute('href');
    }}
    title.append(link);
    const meta = document.createElement('div');
    meta.style.cssText = 'display:flex;justify-content:space-between;align-items:center;margin-top:3px;';
    const badge = document.createElement('span');
    const badgeCls = j.status === 'completed' ? 'pub' : (j.status === 'failed' ? 'draft' : 'type');
    badge.className = 'badge ' + badgeCls;
    badge.textContent = String(j.status || 'unknown') + ' (' + String(j.stage || '') + ')';
    const pages = document.createElement('span');
    pages.textContent = String(Number(j.total_pages) || 0) + ' pages';
    meta.append(badge, pages);
    row.append(title, meta);
    fragment.append(row);
  }});
  body.replaceChildren(fragment);
}}

function syncModalUploadPickers() {{
  const sel = document.getElementById('modal-upload-subject');
  if (!sel) return;
  const opt = sel.selectedOptions[0];
  if (!opt) return;
  const key = opt.dataset.uni + '::' + opt.value;
  const unitSel = document.getElementById('modal-upload-unit');
  if (unitSel) {{
    const emptyUnit = document.createElement('option');
    emptyUnit.value = '';
    emptyUnit.textContent = '(No Unit)';
    unitSel.replaceChildren(emptyUnit);
    (UNITS_BY_SUBJ[key] || []).forEach(u => {{
      const o = document.createElement('option');
      o.value = String(u.unit_order);
      o.textContent = 'Unit ' + u.unit_order + ': ' + u.title;
      unitSel.appendChild(o);
    }});
  }}
  const parentSel = document.getElementById('modal-upload-parent');
  if (parentSel) {{
    const emptyParent = document.createElement('option');
    emptyParent.value = '';
    emptyParent.textContent = 'Select existing document...';
    parentSel.replaceChildren(emptyParent);
    DOC_VERSIONS.filter(
      d => d.subject_code === opt.value && d.university === opt.dataset.uni
    ).forEach(d => {{
      const o = document.createElement('option');
      o.value = d.id;
      o.textContent = d.label;
      parentSel.appendChild(o);
    }});
  }}
}}
const modalSubjSel = document.getElementById('modal-upload-subject');
if (modalSubjSel) {{
  modalSubjSel.addEventListener('change', syncModalUploadPickers);
  syncModalUploadPickers();
}}

const toggleVerChk = document.getElementById('toggle-new-version');
if (toggleVerChk) {{
  toggleVerChk.addEventListener('change', () => {{
    const wrap = document.getElementById('modal-parent-wrap');
    const pubChk = document.getElementById('modal-upload-publish');
    const parentSel = document.getElementById('modal-upload-parent');
    const on = toggleVerChk.checked;
    if (wrap) wrap.style.display = on ? 'block' : 'none';
    if (!on && parentSel) parentSel.value = '';
    if (pubChk) {{
      if (on) {{ pubChk.checked = false; pubChk.disabled = true; }}
      else {{ pubChk.disabled = false; }}
    }}
  }});
}}

const dropzone = document.getElementById('upload-dropzone');
const fileInput = document.getElementById('modal-upload-file');
function renderSelectedQueuePreview(files) {{
  const box = document.getElementById('modal-upload-queue');
  if (!box) return;
  if (!files || !files.length) {{
    box.style.display = 'none';
    box.replaceChildren();
    return;
  }}
  box.style.display = 'block';
  box.replaceChildren();
  Array.from(files).forEach((f, idx) => {{
    const row = document.createElement('div');
    row.id = 'upload-queue-row-' + idx;
    row.style.cssText = (
      'display:flex;justify-content:space-between;align-items:center;'
      + 'gap:10px;padding:4px 2px;'
      + (idx ? 'border-top:1px solid var(--border);' : '')
    );
    const nameEl = document.createElement('span');
    nameEl.style.cssText = (
      'font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;'
    );
    nameEl.textContent = f.name;
    const statusEl = document.createElement('span');
    statusEl.className = 'status-msg';
    statusEl.style.cssText = 'white-space:nowrap;font-size:0.78rem;';
    statusEl.textContent = (f.size / (1024 * 1024)).toFixed(2) + ' MB · Ready';
    row.appendChild(nameEl);
    row.appendChild(statusEl);
    box.appendChild(row);
  }});
}}
if (dropzone && fileInput) {{
  dropzone.addEventListener('click', () => fileInput.click());
  const updateFileLabel = () => {{
    const lbl = document.getElementById('dropzone-file-label');
    const files = Array.from(fileInput.files || []);
    if (lbl && files.length === 1) {{
      lbl.textContent = 'Selected: ' + files[0].name;
    }} else if (lbl && files.length > 1) {{
      const totalMb = files.reduce((acc, f) => acc + f.size, 0) / (1024 * 1024);
      lbl.textContent = 'Selected ' + files.length + ' files (' + totalMb.toFixed(1) + ' MB)';
    }}
    renderSelectedQueuePreview(files);
  }};
  fileInput.addEventListener('change', updateFileLabel);
  dropzone.addEventListener('dragover', (e) => {{
    e.preventDefault();
    dropzone.classList.add('dragover');
  }});
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
  dropzone.addEventListener('drop', (e) => {{
    e.preventDefault();
    dropzone.classList.remove('dragover');
    if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {{
      const dt = new DataTransfer();
      let skipped = 0;
      for (const f of e.dataTransfer.files) {{
        if (/\\.(pdf|pptx|docx)$/i.test(f.name)) dt.items.add(f);
        else skipped += 1;
      }}
      if (dt.files.length) {{
        fileInput.files = dt.files;
        updateFileLabel();
        if (skipped) {{
          const lbl = document.getElementById('dropzone-file-label');
          if (lbl) lbl.textContent += ' (' + skipped + ' unsupported skipped)';
        }}
      }}
    }}
  }});
}}

async function pollIngestionJob(jobId, statusEl, onDone, onFail) {{
  for (let i = 0; i < 300; i++) {{
    const r = await fetch('/api/jobs/' + jobId);
    if (!r.ok) {{
      statusEl.classList.add('err');
      statusEl.textContent = 'Job check failed: ' + (await r.text());
      if (onFail) onFail();
      return;
    }}
    const j = await r.json();
    statusEl.classList.remove('err');
    statusEl.textContent = j.status + ' (' + j.stage + ')...';
    if (j.status === 'completed') {{ onDone(j); return; }}
    if (j.status === 'failed') {{
      statusEl.classList.add('err');
      statusEl.textContent = 'Failed: ' + (j.error_message || 'Unknown error');
      if (onFail) onFail(j);
      return;
    }}
    await new Promise(res => setTimeout(res, 1000));
  }}
  statusEl.textContent = 'Processing in background; check bell menu shortly.';
  if (onDone) onDone(null);
}}

const modalUploadForm = document.getElementById('modal-upload-form');
if (modalUploadForm) {{
  modalUploadForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const st = document.getElementById('modal-upload-status');
    const submitBtn = document.getElementById('modal-upload-submit');
    const cancelBtn = document.getElementById('modal-upload-cancel');
    const refreshBtn = document.getElementById('modal-upload-refresh');
    const files = Array.from(fileInput?.files || []);
    if (!files.length) {{
      st.classList.add('err');
      st.textContent = 'Select at least one file.';
      return;
    }}
    const isVer = document.getElementById('toggle-new-version')?.checked;
    if (isVer && files.length > 1) {{
      st.classList.add('err');
      st.textContent = 'New version upload accepts 1 file at a time.';
      return;
    }}
    st.classList.remove('err');
    if (refreshBtn) refreshBtn.style.display = 'none';
    if (submitBtn) submitBtn.disabled = true;
    if (cancelBtn) cancelBtn.textContent = 'Run in Background';
    renderSelectedQueuePreview(files);
    const dot = document.getElementById('jobs-notif-dot');
    if (dot) dot.classList.add('active');

    const baseFd = new FormData(e.target);
    const baseOrder = Number(baseFd.get('doc_order') || 1);
    const sel = document.getElementById('modal-upload-subject');
    const uniVal = sel?.selectedOptions[0]?.dataset.uni || '';
    const pollTasks = [];
    let completed = 0;
    let failed = 0;

    st.textContent = 'Queuing ' + files.length + ' file(s)...';
    for (let idx = 0; idx < files.length; idx++) {{
      const f = files[idx];
      const rowStatus = document.querySelector('#upload-queue-row-' + idx + ' .status-msg');
      if (rowStatus) rowStatus.textContent = 'Uploading...';
      const fd = new FormData();
      fd.set('file', f);
      fd.set('subject_code', baseFd.get('subject_code') || '');
      fd.set('doc_type', baseFd.get('doc_type') || 'slides');
      fd.set('doc_order', String(baseOrder + idx));
      fd.set('async_mode', 'true');
      const textOnly = baseFd.has('text_only');
      fd.set('parse_images', textOnly ? 'false' : 'true');
      fd.set('render_pages', textOnly ? 'false' : 'true');
      fd.set('deep_extraction', baseFd.has('deep_extraction') ? 'true' : 'false');
      if (uniVal) fd.set('university', uniVal);
      if (baseFd.get('unit_order')) fd.set('unit_order', baseFd.get('unit_order'));
      if (isVer && baseFd.get('parent_document_id')) {{
        fd.set('parent_document_id', baseFd.get('parent_document_id'));
        fd.set('is_published', 'false');
      }} else {{
        fd.set('is_published', baseFd.has('is_published') ? 'true' : 'false');
      }}

      const res = await fetch('/api/documents/upload', {{ method: 'POST', body: fd }});
      if (res.status === 202) {{
        const job = await res.json();
        if (rowStatus) rowStatus.textContent = 'queued...';
        if (typeof refreshBackgroundJobsBanner === 'function') refreshBackgroundJobsBanner();
        pollTasks.push(new Promise((resolve) => {{
          pollIngestionJob(
            job.job_id,
            rowStatus || st,
            (done) => {{
              if (done && rowStatus) rowStatus.textContent = 'Done';
              completed += 1;
              resolve(done);
            }},
            () => {{
              failed += 1;
              resolve(null);
            }}
          );
        }}));
      }} else if (res.ok) {{
        const data = await res.json();
        if (rowStatus) rowStatus.textContent = 'Done';
        completed += 1;
        pollTasks.push(Promise.resolve(data));
      }} else {{
        failed += 1;
        if (rowStatus) {{
          rowStatus.classList.add('err');
          rowStatus.textContent = await res.text();
        }}
      }}
    }}

    if (pollTasks.length) {{
      st.textContent = 'Processing ' + pollTasks.length + ' queued document(s) in background...';
      const results = await Promise.all(pollTasks);
      if (typeof loadRecentJobs === 'function') loadRecentJobs();
      if (files.length === 1 && results[0] && results[0].document_id) {{
        const documentPath = internalUuidPath('/ui/documents/', results[0].document_id);
        if (documentPath) {{
          window.location.assign(documentPath);
          return;
        }}
      }}
      st.textContent = 'Finished: ' + completed + ' completed, ' + failed + ' failed.';
      if (failed) st.classList.add('err');
      if (refreshBtn) refreshBtn.style.display = 'inline-flex';
    }} else {{
      st.classList.add('err');
      st.textContent = 'Upload failed.';
    }}
    if (submitBtn) submitBtn.disabled = false;
    if (cancelBtn) cancelBtn.textContent = 'Close';
  }});
}}

const modalSubjectForm = document.getElementById('modal-subject-form');
if (modalSubjectForm) {{
  modalSubjectForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const st = document.getElementById('modal-subject-status');
    const fd = new FormData(e.target);
    const res = await fetch('/api/subjects', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        university: fd.get('university'),
        code: fd.get('code'),
        name: fd.get('name'),
        term: fd.get('term') || null
      }})
    }});
    if (res.ok) {{
      const uploadModal = document.getElementById('upload-modal');
      if (uploadModal?.classList.contains('open')) {{
        const subject = await res.json();
        const uploadSubject = document.getElementById('modal-upload-subject');
        if (uploadSubject) {{
          const option = document.createElement('option');
          option.value = subject.code;
          option.dataset.uni = subject.university;
          option.textContent = subject.code + ' — ' + subject.name;
          uploadSubject.appendChild(option);
          uploadSubject.value = subject.code;
          uploadSubject.dispatchEvent(new Event('change'));
        }}
        closeModal('subject-modal');
        e.target.reset();
        st.classList.remove('err');
        st.textContent = '';
      }} else {{ location.reload(); }}
    }} else {{
      st.classList.add('err');
      st.textContent = await res.text();
    }}
  }});
}}

const modalGroupForm = document.getElementById('modal-group-form');
if (modalGroupForm) {{
  modalGroupForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const st = document.getElementById('modal-group-status');
    const fd = new FormData(e.target);
    const res = await fetch('/api/groups', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        name: fd.get('name'),
        is_discoverable: fd.has('is_discoverable'),
        is_public: fd.has('is_public'),
        require_publish_approval: fd.has('require_publish_approval')
      }})
    }});
    if (res.ok) {{
      const g = await res.json();
      const groupPath = internalUuidPath('/ui/groups/', g.id);
      if (groupPath) window.location.assign(groupPath);
    }}
    else {{
      st.classList.add('err');
      st.textContent = await res.text();
    }}
  }});
}}

async function openSharePersonalModal(groupId) {{
  if (groupId) window.ACTIVE_GROUP_ID = groupId;
  openModal('share-personal-modal');
  const box = document.getElementById('share-personal-list');
  const st = document.getElementById('modal-share-status');
  const search = document.getElementById('share-personal-search');
  const approvalNote = document.getElementById('share-approval-note');
  if (st) {{ st.textContent = ''; st.classList.remove('err'); }}
  if (!box) return;
  box.textContent = 'Loading your personal subjects...';
  if (search) search.value = '';
  if (approvalNote) approvalNote.textContent = window.GROUP_REQUIRE_APPROVAL
    ? 'New selections will be visible to other members after the group leader approves them.'
    : 'Selected files will be available to group members after sharing.';
  try {{
    const res = await fetch('/api/workspaces/personal/subjects');
    if (!res.ok) {{ box.textContent = 'Could not load Personal Library subjects. Please try again.'; return; }}
    const subjects = await res.json();
    if (!subjects.length) {{ box.textContent = 'No subjects found in your Personal Library yet.'; return; }}
    box.replaceChildren();
    subjects.forEach((subject) => {{
      const wrap = document.createElement('section');
      wrap.className = 'share-subject-row';
      wrap.dataset.searchText = (subject.code + ' ' + subject.name + ' ' + subject.documents.map((doc) => doc.title).join(' ')).toLowerCase();
      const heading = document.createElement('div');
      heading.className = 'share-subject-heading';
      const label = document.createElement('label');
      const subjectCheck = document.createElement('input');
      subjectCheck.type = 'checkbox';
      subjectCheck.name = 'subj_ids';
      subjectCheck.value = subject.id;
      subjectCheck.disabled = !subject.documents.length;
      const subjectTitle = document.createElement('span');
      subjectTitle.className = 'share-subject-title';
      subjectTitle.textContent = subject.code + ' — ' + subject.name + ' (' + subject.documents.length + ')';
      label.append(subjectCheck, subjectTitle);
      heading.append(label);

      const documentList = document.createElement('div');
      documentList.className = 'share-document-list';
      subject.documents.forEach((doc) => {{
        const row = document.createElement('label');
        row.className = 'share-document-row';
        const check = document.createElement('input');
        check.type = 'checkbox';
        check.name = 'doc_ids';
        check.value = doc.id;
        check.dataset.subjectId = subject.id;
        const shared = (window.GROUP_SHARED_DOCUMENTS || {{}})[doc.id];
        check.disabled = Boolean(shared);
        const title = document.createElement('span');
        title.textContent = doc.title + (doc.total_pages ? ' · ' + doc.total_pages + ' pages' : '');
        row.append(check, title);
        if (shared) {{
          row.classList.add('is-shared');
          const state = document.createElement('span');
          state.className = 'share-document-status';
          state.textContent = shared.approved ? 'Already shared' : 'Pending approval';
          row.append(state);
        }} else if (window.GROUP_REQUIRE_APPROVAL) {{
          const state = document.createElement('span');
          state.className = 'share-document-status needs-approval';
          state.textContent = 'Leader approval';
          row.append(state);
        }}
        check.addEventListener('change', () => {{
          const available = Array.from(documentList.querySelectorAll('input[name="doc_ids"]:not(:disabled)'));
          const checked = available.filter((input) => input.checked);
          subjectCheck.checked = available.length > 0 && checked.length === available.length;
          subjectCheck.indeterminate = checked.length > 0 && checked.length < available.length;
        }});
        documentList.append(row);
      }});

      const toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'share-subject-toggle';
      toggle.setAttribute('aria-expanded', 'false');
      toggle.textContent = subject.documents.length ? 'Show files' : 'No ready files';
      toggle.disabled = !subject.documents.length;
      toggle.addEventListener('click', () => {{
        const open = documentList.classList.toggle('open');
        toggle.setAttribute('aria-expanded', String(open));
        toggle.textContent = open ? 'Hide files' : 'Show files';
      }});
      heading.append(toggle);
      subjectCheck.addEventListener('change', () => {{
        documentList.querySelectorAll('input[name="doc_ids"]:not(:disabled)').forEach((input) => {{ input.checked = subjectCheck.checked; }});
        subjectCheck.indeterminate = false;
      }});
      wrap.append(heading, documentList);
      box.append(wrap);
    }});
  }} catch (error) {{
    box.textContent = 'Could not load Personal Library subjects. Please try again.';
  }}
}}

const modalShareForm = document.getElementById('modal-share-personal-form');
if (modalShareForm) {{
  document.getElementById('share-personal-search')?.addEventListener('input', (event) => {{
    const query = event.currentTarget.value.trim().toLowerCase();
    document.querySelectorAll('#share-personal-list .share-subject-row').forEach((row) => {{
      row.hidden = !row.dataset.searchText.includes(query);
    }});
  }});
  modalShareForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const st = document.getElementById('modal-share-status');
    const fd = new FormData(e.target);
    const subjectIds = fd.getAll('subj_ids');
    const selectedSubjects = new Set(subjectIds);
    // A selected subject already means "share all ready files in this subject".
    // Omit its checked child boxes to avoid sending the same documents twice
    // and keep whole-subject selections independent of the per-file limit.
    const docIds = Array.from(document.querySelectorAll(
      '#share-personal-list input[name="doc_ids"]:checked'
    ))
      .filter((input) => !selectedSubjects.has(input.dataset.subjectId))
      .map((input) => input.value);
    if (!subjectIds.length && !docIds.length) {{
      st.classList.add('err');
      st.textContent = 'Select at least one subject or file.';
      return;
    }}
    const targetGid = window.ACTIVE_GROUP_ID;
    if (!targetGid) {{
      st.classList.add('err');
      st.textContent = 'Group ID missing.';
      return;
    }}
    st.classList.remove('err');
    st.textContent = 'Adding...';
    const submit = modalShareForm.querySelector('button[type="submit"]');
    if (submit) {{ submit.disabled = true; submit.textContent = 'Sharing…'; }}
    try {{
      const res = await fetch('/api/groups/' + targetGid + '/items', {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json'}},
        body: JSON.stringify({{ subject_ids: subjectIds, document_ids: docIds }})
      }});
      if (res.ok) {{ location.reload(); return; }}
      st.classList.add('err');
      st.textContent = await res.text();
    }} catch (error) {{
      st.classList.add('err');
      st.textContent = 'Could not share selected materials. Check your connection and try again.';
    }} finally {{
      if (submit) {{ submit.disabled = false; submit.textContent = 'Share selected materials'; }}
    }}
  }});
}}

const modalJoinForm = document.getElementById('modal-join-form');
if (modalJoinForm) {{
  modalJoinForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const st = document.getElementById('modal-join-status');
    const fd = new FormData(e.target);
    const code = String(fd.get('code') || '').trim();
    if (code.toUpperCase().startsWith('GRP-')) {{
      const res = await fetch('/api/groups/join-code', {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json'}},
        body: JSON.stringify({{ code }})
      }});
      if (res.ok) {{
        const g = await res.json();
        const groupPath = internalUuidPath('/ui/groups/', g.id);
        if (groupPath) window.location.assign(groupPath);
      }} else {{
        st.classList.add('err');
        st.textContent = await res.text();
      }}
      return;
    }}
    const res = await fetch('/api/workspaces/join-invite', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ code }})
    }});
    if (res.ok) {{ window.location.href = '/app'; }}
    else {{
      st.classList.add('err');
      st.textContent = await res.text();
    }}
  }});
}}

async function toggleDocPublish(docId, nextPub) {{
  const res = await fetch('/api/documents/' + docId, {{
    method: 'PATCH',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ is_published: nextPub }})
  }});
  if (res.ok) location.reload();
  else alert(await res.text());
}}

function deleteDocFromEl(el) {{
  if (!el) return;
  deleteDoc(el.dataset.docId || '', el.dataset.docTitle || '');
}}
async function deleteDoc(docId, title) {{
  if (!confirm('Delete "' + title + '" and its rendered slides?')) return;
  const res = await fetch('/api/documents/' + docId, {{ method: 'DELETE' }});
  if (res.ok) location.reload();
  else alert(await res.text());
}}

async function copyMcpUrl() {{
  const el = document.getElementById('mcp-endpoint-url');
  const msg = document.getElementById('copy-mcp-msg');
  if (!el) return;
  try {{
    await navigator.clipboard.writeText(el.textContent.trim());
    if (msg) {{ msg.classList.remove('err'); msg.textContent = 'Copied'; }}
  }} catch (error) {{
    if (msg) {{ msg.classList.add('err'); msg.textContent = 'Copy was blocked by your browser'; }}
  }}
}}
{extra_script}
</script>
</body>
</html>"""


def subject_color_class(index: int) -> str:
    palette = ("ico-blue", "ico-purple", "ico-emerald", "ico-amber")
    return palette[index % len(palette)]


def fmt_date(dt) -> str:
    if dt is None:
        return "—"
    return dt.strftime("%b %d, %Y")


def icon_stat_database() -> str:
    return icon_database(19)
