"""Server-rendered Unified Portal (Personal & University) and Slide Inspector."""

import html
import uuid

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import PortalContext, PortalUiDep
from acadmess.api.ui.pages_portal import router as portal_router
from acadmess.db.models import (
    Document,
    Page,
)
from acadmess.services.workspaces import QuotaUsage

router = APIRouter(tags=["inspector-ui"])
router.include_router(portal_router)

_BASE_CSS = """
:root {
  --bg: #f4f6fb; --card: #ffffff; --border: #dde3ee;
  --text: #141c2b; --muted: #5a667c; --accent: #2563eb; --accent-dark: #1d4ed8;
  --accent-soft: #eff6ff; --badge: #eef2f7; --ok-bg: #dcfce7; --ok-fg: #166534;
  --warn-bg: #fef3c7; --warn-fg: #92400e; --danger: #dc2626;
}
* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.5; }
header { background: var(--card); border-bottom: 1px solid var(--border); padding: 12px 24px;
  display: flex; justify-content: space-between; align-items: center; gap: 14px; flex-wrap: wrap; }
header a { color: var(--accent); text-decoration: none; font-weight: 600; }
.hdr-left, .hdr-right { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.ws-switch { display: flex; align-items: center; gap: 6px; margin: 0; }
.ws-switch select { width: auto; min-width: 220px; padding: 5px 10px; font-size: 0.85rem; }
.quota-pill { display: inline-flex; align-items: center; gap: 8px; background: #f8fafc;
  border: 1px solid var(--border); border-radius: 999px; padding: 4px 12px; font-size: 0.78rem; }
.quota-bar { width: 72px; height: 7px; border-radius: 999px; background: #e2e8f0;
  overflow: hidden; }
.quota-fill { height: 100%; background: var(--accent); }
main { max-width: 1400px; margin: 22px auto; padding: 0 20px 40px; }
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 16px; }
.kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px; margin-bottom: 16px; }
.kpi { background: var(--card); border: 1px solid var(--border); border-radius: 10px;
  padding: 14px 16px; }
.kpi .val { font-size: 1.55rem; font-weight: 700; line-height: 1.2; }
.kpi .lbl { font-size: 0.8rem; color: var(--muted); font-weight: 600; }
.card { background: var(--card); border: 1px solid var(--border); border-radius: 10px;
  padding: 18px; margin-bottom: 16px; }
h1, h2, h3 { margin-top: 0; }
label { display: block; font-size: 0.82rem; font-weight: 600;
  margin: 8px 0 4px; color: var(--muted); }
input, select, textarea { width: 100%; padding: 8px 10px; border: 1px solid var(--border);
  border-radius: 6px; font: inherit; background: #fff; }
input[type="checkbox"] { width: auto; margin-right: 6px; }
button, .btn { display: inline-block; margin-top: 8px; padding: 7px 13px; border: 0;
  border-radius: 6px; background: var(--accent); color: #fff; font-weight: 600;
  font-size: 0.88rem; cursor: pointer; text-decoration: none; }
button:hover, .btn:hover { background: var(--accent-dark); }
button.secondary, .btn.secondary { background: #475569; }
button.ghost, .btn.ghost { background: #f1f5f9; color: var(--text);
  border: 1px solid var(--border); }
button.danger { background: var(--danger); }
button.sm { margin-top: 0; padding: 4px 9px; font-size: 0.78rem; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.76rem;
  font-weight: 600; background: var(--badge); color: var(--text); margin-right: 4px; }
.badge.pub { background: var(--ok-bg); color: var(--ok-fg); }
.badge.draft { background: var(--warn-bg); color: var(--warn-fg); }
.badge.ver { background: var(--accent-soft); color: var(--accent-dark); }
.filter-bar { display: grid; grid-template-columns: 2fr 1fr 1fr 1fr 1fr auto;
  gap: 10px; align-items: end; }
@media (max-width: 980px) { .filter-bar { grid-template-columns: 1fr 1fr; } }
.tabs { display: flex; gap: 8px; margin-bottom: 14px; flex-wrap: wrap; }
.tab-btn { margin-top: 0; background: var(--card); color: var(--muted);
  border: 1px solid var(--border); padding: 9px 16px; border-radius: 8px; }
.tab-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
.tab-panel { display: none; }
.tab-panel.active { display: block; }
.slide-split { display: grid; grid-template-columns: 1.05fr 1fr; gap: 20px; align-items: start; }
@media (max-width: 960px) { .slide-split { grid-template-columns: 1fr; } }
.slide-img { width: 100%; border: 1px solid var(--border); border-radius: 8px; background: #fff; }
.crop-img { max-width: 100%; max-height: 220px;
  border: 1px solid var(--border); border-radius: 6px; }
pre { background: #f8fafc; border: 1px solid var(--border); border-radius: 6px; padding: 10px;
  white-space: pre-wrap; word-break: break-word; font-size: 0.88rem; }
table.doc-list { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
table.doc-list th, table.doc-list td { text-align: left; padding: 9px 10px;
  border-bottom: 1px solid var(--border); vertical-align: middle; }
table.doc-list th { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.03em;
  color: var(--muted); }
.actions { display: flex; gap: 6px; flex-wrap: wrap; }
.status-msg { font-size: 0.85rem; color: #059669; margin-left: 8px; }
.hint-box { background: var(--accent-soft); border: 1px solid #bfdbfe; color: #1e40af;
  padding: 9px 12px; border-radius: 8px; font-size: 0.84rem; margin-top: 8px; }
.mcp-url-box { display: flex; gap: 8px; align-items: center; margin: 10px 0; flex-wrap: wrap; }
.mcp-url-box code { flex: 1; background: #0f172a; color: #f8fafc; padding: 10px 14px;
  border-radius: 8px; font-size: 0.92rem; word-break: break-all; }
.jump-strip { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 10px; }
.jump-strip a { padding: 3px 8px; border-radius: 6px; background: var(--badge);
  color: var(--text); text-decoration: none; font-size: 0.78rem; font-weight: 600; }
details summary { cursor: pointer; font-weight: 600; color: var(--accent); }
"""


def _esc(val: object) -> str:
    return html.escape("" if val is None else str(val))


def _is_pub(doc: Document) -> bool:
    raw = getattr(doc, "is_published", None)
    return True if raw is None else bool(raw)


def _ver_num(doc: Document) -> int:
    raw = getattr(doc, "version_number", None)
    return 1 if raw is None else int(raw)


def _render_header_controls(ctx: PortalContext, quota: QuotaUsage | None) -> tuple[str, str]:
    ws_switcher = ""
    if ctx.memberships:
        opts = "".join(
            f'<option value="{ws.id}" {"selected" if ctx.active_workspace_id == ws.id else ""}>'
            f'{_esc(ws.kind.title())}: {_esc(ws.name)} ({_esc(mem.role)})</option>'
            for ws, mem in ctx.memberships
        )
        ws_switcher = (
            '<form class="ws-switch" method="post" action="/portal/switch-workspace">'
            f'<select name="workspace_id" onchange="this.form.submit()">{opts}</select>'
            "</form>"
        )

    quota_html = ""
    if quota is not None:
        bar_color = "#dc2626" if quota.percent_used >= 90 else "#2563eb"
        quota_html = (
            f'<div class="quota-pill" title="Workspace storage &amp; documents quota">'
            f'<span>{quota.used_mb} / {quota.max_mb} MB &middot; '
            f'{quota.used_documents}/{quota.max_documents} docs</span>'
            f'<div class="quota-bar"><div class="quota-fill" '
            f'style="width:{quota.percent_used}%;background:{bar_color};"></div></div>'
            f"</div>"
        )

    user_badge = ""
    if ctx.user is not None:
        user_badge = (
            f'<span class="badge ver">{_esc(ctx.user.email)} ({_esc(ctx.role)})</span>'
        )
    return ws_switcher + quota_html, user_badge


def _layout(
    title: str,
    body: str,
    *,
    ctx: PortalContext | None = None,
    quota: QuotaUsage | None = None,
    show_logout: bool = False,
) -> HTMLResponse:
    hdr_extra = ""
    user_badge = ""
    if ctx is not None:
        hdr_extra, user_badge = _render_header_controls(ctx, quota)

    logout_href = "/logout" if (ctx is not None and ctx.memberships) else "/admin/logout"
    logout_link = f' &middot; <a href="{logout_href}">Logout</a>' if show_logout else ""
    portal_label = "Personal Workspace"
    if ctx and ctx.active_workspace is not None:
        portal_label = f"{ctx.active_workspace.name} ({ctx.active_workspace.kind.title()})"
    elif ctx is None or ctx.active_workspace is None:
        portal_label = "Faculty &amp; Academic Knowledge Portal"

    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{_esc(title)} — Acadmess</title>
  <style>{_BASE_CSS}</style>
</head>
<body>
  <header>
    <div class="hdr-left">
      <div><a href="/">Acadmess</a> &middot; {portal_label}</div>
      {hdr_extra}
    </div>
    <div class="hdr-right">
      {user_badge}
      <a href="/docs">REST API Docs</a>{logout_link}
    </div>
  </header>
  <main>{body}</main>
</body>
</html>"""
    return HTMLResponse(content=page)


@router.get("/ui/documents/{document_id}", response_class=HTMLResponse)
def slide_inspector(
    document_id: uuid.UUID,
    ctx: PortalUiDep,
) -> HTMLResponse:
    container = ctx.container
    if not ctx.can_edit_courses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor, owner, or admin privileges required for Slide Inspector.",
        )

    quota: QuotaUsage | None = None
    with container.session_provider() as session:
        doc = session.scalar(
            select(Document)
            .options(
                selectinload(Document.subject),
                selectinload(Document.pages).selectinload(Page.tables),
                selectinload(Document.pages).selectinload(Page.visual_assets),
            )
            .where(Document.id == document_id)
        )
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document {document_id} not found.",
            )
        ctx.assert_subject_access(doc.subject, write=True)

        if ctx.active_workspace_id is not None:
            quota = container.workspace_service.get_quota_usage(session, ctx.active_workspace_id)

        group_id = getattr(doc, "version_group_id", None)
        if group_id is not None:
            versions = list(
                session.scalars(
                    select(Document)
                    .where(Document.version_group_id == group_id)
                    .order_by(Document.version_number.desc(), Document.created_at.desc())
                ).all()
            )
        else:
            versions = [doc]

        is_pub = _is_pub(doc)
        ver = _ver_num(doc)
        pub_btn_label = (
            "Unpublish (Make Draft)"
            if is_pub
            else f"Publish v{ver} (Replace Live)"
        )
        next_pub = "false" if is_pub else "true"

        version_rows = ""
        for v in versions:
            v_pub = _is_pub(v)
            v_num = _ver_num(v)
            v_badge = (
                "<span class='badge pub'>LIVE</span>"
                if v_pub
                else "<span class='badge draft'>Draft / Archived</span>"
            )
            current_tag = " <strong>(Viewing)</strong>" if v.id == doc.id else ""
            created = v.created_at.strftime("%Y-%m-%d %H:%M") if v.created_at else "—"
            action_btn = (
                "<span class='badge'>Active</span>"
                if v_pub
                else (
                    f"<button type='button' class='sm' "
                    f"onclick=\"publishVersion('{v.id}')\">"
                    f"{'Rollback / ' if v_num < ver else ''}Publish v{v_num}</button>"
                )
            )
            version_rows += (
                f"<tr>"
                f"<td><span class='badge ver'>v{v_num}</span>{current_tag}</td>"
                f"<td>{_esc(v.source_filename)}</td>"
                f"<td>{v.total_pages}</td>"
                f"<td>{v_badge}</td>"
                f"<td>{_esc(created)}</td>"
                f"<td><div class='actions'>"
                f"<a class='btn sm ghost' href='/ui/documents/{v.id}'>Inspect</a>"
                f"{action_btn}"
                f"</div></td>"
                f"</tr>"
            )

        sorted_pages = sorted(doc.pages, key=lambda p: p.page_number)
        jump_links = "".join(
            f"<a href='#page-{p.page_number}'>Slide {p.page_number}</a>"
            for p in sorted_pages
        )

        page_cards: list[str] = []
        for page in sorted_pages:
            badges = [f"<span class='badge'>Page {page.page_number}</span>"]
            if page.has_visuals:
                badges.append("<span class='badge'>visuals</span>")
            if page.has_tables:
                badges.append("<span class='badge'>tables</span>")
            if page.has_equations:
                badges.append("<span class='badge'>equations</span>")

            if page.rendered_image_key:
                left_html = (
                    f"<img class='slide-img' src='/api/pages/{page.id}/image' "
                    f"alt='Page {page.page_number}' />"
                )
            else:
                left_html = "<p class='badge'>No rendered slide image stored.</p>"

            tables_html = "".join(
                f"<h4>Table {t.table_index + 1}</h4><pre>{_esc(t.markdown_table)}</pre>"
                for t in sorted(page.tables, key=lambda item: item.table_index)
            )
            notes_html = (
                f"<h4>Speaker Notes</h4><pre>{_esc(page.speaker_notes)}</pre>"
                if page.speaker_notes
                else ""
            )

            assets_html = ""
            for asset in sorted(page.visual_assets, key=lambda a: a.asset_index):
                assets_html += f"""
<div class="card" style="margin-top:12px;">
  <div><strong>Visual Asset #{asset.asset_index + 1}</strong>
    ({_esc(asset.asset_type)} / {_esc(asset.confidence)})</div>
  <img class="crop-img" src="/api/assets/{asset.id}/image" alt="Asset {asset.asset_index}" />
  <form class="asset-form" data-asset-id="{asset.id}">
    <label>Title</label>
    <input name="title" value="{_esc(asset.title or '')}" />
    <label>Description</label>
    <textarea name="description" rows="3">{_esc(asset.description)}</textarea>
    <label>Extracted LaTeX</label>
    <input name="extracted_latex" value="{_esc(asset.extracted_latex or '')}" />
    <button type="submit">Save Asset Metadata</button>
    <span class="status-msg"></span>
  </form>
</div>"""

            page_cards.append(
                f"""
<div class="card" id="page-{page.page_number}">
  <div style="margin-bottom:10px;">
    {''.join(badges)}
    <strong>{_esc(page.slide_title or f'Page {page.page_number}')}</strong>
  </div>
  <div class="slide-split">
    <div>{left_html}</div>
    <div>
      <h4>Extracted Markdown</h4>
      <pre>{_esc(page.clean_markdown or page.raw_text)}</pre>
      {notes_html}
      {tables_html}
      {assets_html}
    </div>
  </div>
</div>"""
            )

        body = f"""
<div class="card">
  <div style="display:flex; justify-content:space-between; align-items:center;
    flex-wrap:wrap; gap:12px;">
    <div>
      <h1 style="margin-bottom:4px;">{_esc(doc.title)} <span class="badge ver">v{ver}</span></h1>
      <div>
        <span class="badge">[{_esc(doc.subject.university)}] {_esc(doc.subject.code)}</span>
        <span class="badge">{_esc(doc.doc_type)}</span>
        <span class="badge">{doc.total_pages} pages</span>
        <span class="badge">{_esc(doc.ingestion_status)}</span>
        <span class="badge {'pub' if is_pub else 'draft'}">
          {'Published' if is_pub else 'Draft'}</span>
      </div>
    </div>
    <div class="actions">
      <button id="publish-btn">{pub_btn_label}</button>
      <button class="secondary" id="reprocess-btn">Reprocess Document</button>
      <button class="danger" id="delete-doc-btn">Delete</button>
      <a class="btn ghost" href="/">&larr; Back to Dashboard</a>
    </div>
  </div>
  <div class="jump-strip">{jump_links}</div>
</div>

<div class="grid-2">
  <div class="card">
    <h3>Version History &amp; Rollback</h3>
    <table class="doc-list">
      <thead><tr><th>Ver</th><th>File</th><th>Pages</th><th>Status</th><th>Uploaded</th><th>Actions</th></tr></thead>
      <tbody>{version_rows}</tbody>
    </table>
  </div>
  <div class="card">
    <h3>Upload Updated Version (Staged as Draft)</h3>
    <p style="font-size:0.86rem;color:var(--muted);margin-top:0;">
      Extracts and renders the updated file into a Draft version so you can verify slides
      before replacing the live student copy.
    </p>
    <form id="new-version-form">
      <label>Updated File (.pdf, .pptx, .docx)</label>
      <input type="file" name="file" accept=".pdf,.pptx,.docx" required />
      <label>Title (optional override)</label>
      <input name="title" value="{_esc(doc.title)}" />
      <button type="submit">Upload Draft Version</button>
      <span id="new-version-status" class="status-msg"></span>
    </form>
  </div>
</div>

{''.join(page_cards)}
<script>
document.querySelectorAll('.asset-form').forEach((form) => {{
  form.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const id = form.dataset.assetId;
    const msg = form.querySelector('.status-msg');
    msg.textContent = 'Saving...';
    const fd = new FormData(form);
    const res = await fetch('/api/assets/' + id, {{
      method: 'PATCH',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        title: fd.get('title') || null,
        description: fd.get('description'),
        extracted_latex: fd.get('extracted_latex') || null,
        confidence: 'high',
        reembed: true
      }})
    }});
    msg.textContent = res.ok ? 'Saved!' : 'Error: ' + (await res.text());
  }});
}});

async function publishVersion(id) {{
  const res = await fetch('/api/documents/' + id, {{
    method: 'PATCH',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ is_published: true }})
  }});
  if (res.ok) {{ window.location.href = '/ui/documents/' + id; }}
  else {{ alert(await res.text()); }}
}}

document.getElementById('publish-btn').addEventListener('click', async () => {{
  const res = await fetch('/api/documents/{doc.id}', {{
    method: 'PATCH',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ is_published: {next_pub} }})
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}});

async function pollJob(jobId, statusEl, onDone) {{
  for (let i = 0; i < 300; i++) {{
    const r = await fetch('/api/jobs/' + jobId);
    if (!r.ok) {{ statusEl.textContent = await r.text(); return; }}
    const j = await r.json();
    statusEl.textContent = 'Status: ' + j.status + ' (' + j.stage + ')...';
    if (j.status === 'completed') {{ onDone(j); return; }}
    if (j.status === 'failed') {{
      statusEl.textContent = 'Failed: ' + (j.error_message || 'Unknown error');
      return;
    }}
    await new Promise(res => setTimeout(res, 1000));
  }}
}}

document.getElementById('reprocess-btn').addEventListener('click', async () => {{
  const btn = document.getElementById('reprocess-btn');
  btn.textContent = 'Queuing...';
  const url = '/api/documents/{doc.id}/reprocess?async_mode=true';
  const res = await fetch(url, {{ method: 'POST' }});
  if (res.status === 202) {{
    const job = await res.json();
    await pollJob(job.job_id, btn, () => location.reload());
  }} else if (res.ok) {{ location.reload(); }}
  else {{ btn.textContent = 'Failed'; alert(await res.text()); }}
}});

document.getElementById('delete-doc-btn').addEventListener('click', async () => {{
  if (!confirm('Delete this document version permanently?')) return;
  const res = await fetch('/api/documents/{doc.id}', {{ method: 'DELETE' }});
  if (res.ok) {{ window.location.href = '/'; }}
  else {{ alert(await res.text()); }}
}});

document.getElementById('new-version-form').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const msg = document.getElementById('new-version-status');
  msg.textContent = 'Uploading Draft version...';
  const fd = new FormData(e.target);
  fd.set('async_mode', 'true');
  const res = await fetch('/api/documents/{doc.id}/versions', {{ method: 'POST', body: fd }});
  if (res.status === 202) {{
    const job = await res.json();
    await pollJob(job.job_id, msg, (done) => {{
      window.location.href = '/ui/documents/' + done.document_id;
    }});
  }} else if (res.ok) {{
    const data = await res.json();
    window.location.href = '/ui/documents/' + data.document_id;
  }} else {{
    msg.textContent = await res.text();
  }}
}});
</script>
"""
    return _layout(
        doc.title,
        body,
        ctx=ctx,
        quota=quota,
        show_logout=container.settings.org_mode,
    )
