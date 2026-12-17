"""Reusable SaaS App Shell components: Sidebar, Topbar, Modals, and shared UI scripts."""

import html
import json

from acadmess.api.deps import PortalContext
from acadmess.api.ui.icons import (
    icon_bell,
    icon_book,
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
from acadmess.api.ui.styles import UI_CSS
from acadmess.services.workspaces import QuotaUsage


def esc(val: object) -> str:
    return html.escape("" if val is None else str(val))


def _nav_link(href: str, icon_svg: str, label: str, key: str, active_nav: str) -> str:
    cls = "nav-link active" if active_nav == key else "nav-link"
    return f'<a class="{cls}" href="{href}">{icon_svg}<span>{label}</span></a>'


def render_sidebar(
    ctx: PortalContext,
    *,
    active_nav: str,
    quota: QuotaUsage | None,
) -> str:
    active_ws = ctx.active_workspace
    is_university_ws = active_ws is not None and active_ws.kind == "university"
    is_uni_admin = (active_ws is None) or (is_university_ws and ctx.role == "admin")

    ws_switcher = ""
    if ctx.memberships:
        opts = []
        for ws, mem in ctx.memberships:
            selected = "selected" if ctx.active_workspace_id == ws.id else ""
            if ws.kind == "personal":
                display_name = (
                    ctx.user.full_name.strip() if ctx.user and ctx.user.full_name else ws.name
                )
                label = f"{display_name} (Personal)"
            else:
                label = f"{ws.name} ({mem.role.title()})"
            opts.append(f'<option value="{ws.id}" {selected}>{esc(label)}</option>')
        ws_switcher = (
            '<div class="ws-picker-wrap">'
            '<form class="ws-picker-form" method="post" action="/portal/switch-workspace">'
            f'<select class="ws-picker" name="workspace_id" '
            f'aria-label="Switch workspace" onchange="this.form.submit()">'
            f'{"".join(opts)}</select></form></div>'
        )
    elif active_ws is None:
        ws_switcher = (
            '<div class="ws-picker-wrap">'
            '<div class="ws-picker" style="cursor:default;">Admin Workspace</div>'
            "</div>"
        )

    primary_nav = "".join(
        [
            _nav_link("/app", icon_home(), "Dashboard", "dashboard", active_nav),
            _nav_link("/ui/subjects", icon_book(), "Subjects", "subjects", active_nav),
            _nav_link("/ui/materials", icon_file(), "Materials", "materials", active_nav),
            _nav_link("/ui/connect", icon_link(), "LLM Connection", "connect", active_nav),
            _nav_link("/ui/settings", icon_settings(), "Settings", "settings", active_nav),
        ]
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
                    "/ui/members", icon_users(), "Members &amp; Teachers", "members", active_nav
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
        fill_color = "#dc2626" if quota.percent_used >= 90 else "#2563eb"
        storage_card = f"""
<div class="storage-box">
  <div class="storage-title">Storage</div>
  <div class="storage-meta">
    {quota.used_mb} MB of {quota.max_mb:g} MB used &middot; {quota.percent_used}%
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
      <span class="brand-mark">{icon_book(18)}</span>
      <span>Acadmess</span>
    </a>
    {ws_switcher}
    <nav class="nav-list" aria-label="Primary Navigation">
      {primary_nav}
    </nav>
    {uni_nav}
  </div>
  {storage_card}
</aside>"""


def render_topbar(ctx: PortalContext, *, search_query: str = "") -> str:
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
        'onclick="openModal(\'join-invite-modal\')">Join University Workspace...</button>'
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

    <button type="button" class="user-trigger" onclick="togglePopover('user-popover')">
      <span class="avatar">{initial}</span>
      <span>{esc(display_name)}</span>
      <span style="color:var(--muted);font-size:0.75rem;">&#9662;</span>
    </button>
    <div class="popover" id="user-popover">
      <div class="popover-hdr">
        <div style="color:var(--text);font-size:0.84rem;">{esc(display_name)}</div>
        <div style="font-weight:500;">{esc(email or 'Local Admin')} &middot; {esc(ctx.role)}</div>
      </div>
      {join_item}
      <a class="popover-item" href="/ui/connect">Connect ChatGPT / Claude</a>
      <a class="popover-item" href="/ui/settings">Workspace Settings</a>
      <a class="popover-item" href="/docs">REST API Docs</a>
      {logout_item}
    </div>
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
          <select class="form-select" name="subject_code" id="modal-upload-subject" required>
            {subject_options_html}
          </select>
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
<div class="modal-backdrop" id="join-invite-modal">
  <div class="modal-card" style="max-width:440px;">
    <div class="modal-hdr">
      <h2 class="modal-title">Join University Workspace</h2>
      <button type="button" class="icon-btn"
        onclick="closeModal('join-invite-modal')">&times;</button>
    </div>
    <p style="margin:0 0 12px;font-size:0.86rem;color:var(--muted);">
      Enter a student invite code provided by your University Admin
      to unlock your enrolled semester.
    </p>
    <form id="modal-join-form">
      <label class="form-label">Student Invite Code</label>
      <input class="form-input" name="code" placeholder="e.g. UNIA-S5-A1B2C3" required />
      <div style="display:flex;align-items:center;gap:10px;margin-top:16px;">
        <button type="submit" class="btn btn-primary">Join Workspace</button>
        <button type="button" class="btn btn-outline"
          onclick="closeModal('join-invite-modal')">Cancel</button>
        <span id="modal-join-status" class="status-msg"></span>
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
    units_json = json.dumps(units_map or {})
    docs_json = json.dumps(doc_versions or [])
    ws_id_str = str(ctx.active_workspace_id) if ctx.active_workspace_id else ""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc(title)} — Acadmess</title>
  <style>{UI_CSS}</style>
</head>
<body>
  <div class="app-shell">
    {sidebar_html}
    <div class="main-col">
      {topbar_html}
      <main class="content-wrap">{body_html}</main>
    </div>
  </div>
  {modals_html}
<script>
const UNITS_BY_SUBJ = {units_json};
const DOC_VERSIONS = {docs_json};
const ACTIVE_WS_ID = {json.dumps(ws_id_str)};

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
    queueBox.innerHTML = '';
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
  }});
}}

function togglePopover(id) {{
  const target = document.getElementById(id);
  if (!target) return;
  const wasOpen = target.classList.contains('open');
  closeAllPopovers();
  if (!wasOpen) {{
    target.classList.add('open');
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
  body.innerHTML = jobs.map(j => {{
    const badgeCls = j.status === 'completed' ? 'pub' : (j.status === 'failed' ? 'draft' : 'type');
    return `<div style="padding:7px 2px;border-bottom:1px solid #f3f4f6;">
      <div style="font-weight:600;color:var(--text);">
        <a href="/ui/documents/${{j.document_id}}">${{j.title || 'Document'}}</a>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:3px;">
        <span class="badge ${{badgeCls}}">${{j.status}} (${{j.stage}})</span>
        <span>${{j.total_pages || 0}} pages</span>
      </div>
    </div>`;
  }}).join('');
}}

function syncModalUploadPickers() {{
  const sel = document.getElementById('modal-upload-subject');
  if (!sel) return;
  const opt = sel.selectedOptions[0];
  if (!opt) return;
  const key = opt.dataset.uni + '::' + opt.value;
  const unitSel = document.getElementById('modal-upload-unit');
  if (unitSel) {{
    unitSel.innerHTML = '<option value="">(No Unit)</option>';
    (UNITS_BY_SUBJ[key] || []).forEach(u => {{
      const o = document.createElement('option');
      o.value = String(u.unit_order);
      o.textContent = 'Unit ' + u.unit_order + ': ' + u.title;
      unitSel.appendChild(o);
    }});
  }}
  const parentSel = document.getElementById('modal-upload-parent');
  if (parentSel) {{
    parentSel.innerHTML = '<option value="">Select existing document...</option>';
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
    box.innerHTML = '';
    return;
  }}
  box.style.display = 'block';
  box.innerHTML = '';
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
        window.location.href = '/ui/documents/' + results[0].document_id;
        return;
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
    if (res.ok) {{ location.reload(); }}
    else {{
      st.classList.add('err');
      st.textContent = await res.text();
    }}
  }});
}}

const modalJoinForm = document.getElementById('modal-join-form');
if (modalJoinForm) {{
  modalJoinForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const st = document.getElementById('modal-join-status');
    const fd = new FormData(e.target);
    const res = await fetch('/api/workspaces/join-invite', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ code: fd.get('code') }})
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

function copyMcpUrl() {{
  const el = document.getElementById('mcp-endpoint-url');
  const msg = document.getElementById('copy-mcp-msg');
  if (!el) return;
  navigator.clipboard?.writeText(el.textContent).then(() => {{
    if (msg) msg.textContent = 'Copied!';
  }});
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
