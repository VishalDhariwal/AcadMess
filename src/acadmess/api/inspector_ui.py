"""Lightweight server-rendered web UI for library management and slide inspection."""

import html
import uuid

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import ContainerDep
from acadmess.db.models import Document, Page

router = APIRouter(tags=["inspector-ui"])

_BASE_CSS = """
:root {
  --bg: #f6f7fb; --card: #ffffff; --border: #dde2ec;
  --text: #1b2432; --muted: #5a6578; --accent: #2563eb;
  --accent-soft: #eff6ff; --badge: #eef2f7;
}
* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.5; }
header { background: var(--card); border-bottom: 1px solid var(--border); padding: 14px 24px;
  display: flex; justify-content: space-between; align-items: center; }
header a { color: var(--accent); text-decoration: none; font-weight: 600; }
main { max-width: 1360px; margin: 24px auto; padding: 0 20px; }
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 18px; }
.card { background: var(--card); border: 1px solid var(--border); border-radius: 10px;
  padding: 18px; margin-bottom: 18px; }
h1, h2, h3 { margin-top: 0; }
label { display: block; font-size: 0.85rem; font-weight: 600;
  margin: 8px 0 4px; color: var(--muted); }
input, select, textarea { width: 100%; padding: 8px 10px; border: 1px solid var(--border);
  border-radius: 6px; font: inherit; background: #fff; }
button { margin-top: 10px; padding: 8px 14px; border: 0; border-radius: 6px;
  background: var(--accent); color: #fff; font-weight: 600; cursor: pointer; }
button.secondary { background: #475569; }
button.danger { background: #dc2626; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.78rem;
  background: var(--badge); color: var(--text); margin-right: 6px; }
.slide-split { display: grid; grid-template-columns: 1.05fr 1fr; gap: 20px; align-items: start; }
@media (max-width: 960px) { .slide-split { grid-template-columns: 1fr; } }
.slide-img { width: 100%; border: 1px solid var(--border); border-radius: 8px; background: #fff; }
.crop-img { max-width: 100%; max-height: 220px;
  border: 1px solid var(--border); border-radius: 6px; }
pre { background: #f8fafc; border: 1px solid var(--border); border-radius: 6px; padding: 10px;
  white-space: pre-wrap; word-break: break-word; font-size: 0.88rem; }
table.doc-list { width: 100%; border-collapse: collapse; }
table.doc-list th, table.doc-list td { text-align: left; padding: 8px 10px;
  border-bottom: 1px solid var(--border); }
.status-msg { font-size: 0.85rem; color: #059669; margin-left: 8px; }
"""


def _esc(val: object) -> str:
    return html.escape("" if val is None else str(val))


def _layout(title: str, body: str) -> HTMLResponse:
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
    <div><a href="/">Acadmess</a> &middot; Personal Academic Knowledge Engine</div>
    <div><a href="/docs">REST API Docs</a></div>
  </header>
  <main>{body}</main>
</body>
</html>"""
    return HTMLResponse(content=page)


@router.get("/", response_class=HTMLResponse)
def library_dashboard(container: ContainerDep) -> HTMLResponse:
    with container.session_provider() as session:
        subjects = container.course_service.list_subjects(session)
        docs = session.scalars(
            select(Document)
            .options(selectinload(Document.subject), selectinload(Document.unit))
            .order_by(Document.created_at.desc())
        ).all()

        subj_options = "".join(
            f'<option value="{_esc(s.code)}">{_esc(s.code)} — {_esc(s.name)}</option>'
            for s in subjects
        )
        subj_cards = "".join(
            f"<li><strong>{_esc(s.code)}</strong>: {_esc(s.name)}"
            + (f" ({_esc(s.term)})" if s.term else "")
            + "</li>"
            for s in subjects
        ) or "<li>No subjects registered yet.</li>"

        doc_rows = ""
        for doc in docs:
            unit_label = f"Unit {doc.unit.unit_order}: {doc.unit.title}" if doc.unit else "—"
            doc_rows += (
                f"<tr>"
                f"<td><strong>{_esc(doc.subject.code)}</strong></td>"
                f"<td><a href='/ui/documents/{doc.id}'>{_esc(doc.title)}</a></td>"
                f"<td>{_esc(unit_label)}</td>"
                f"<td>{_esc(doc.doc_type)}</td>"
                f"<td>{doc.total_pages}</td>"
                f"<td><span class='badge'>{_esc(doc.ingestion_status)}</span></td>"
                f"</tr>"
            )

    if not doc_rows:
        doc_rows = "<tr><td colspan='6'>No documents ingested yet.</td></tr>"

    body = f"""
<div class="grid-2">
  <div class="card">
    <h2>Create Subject</h2>
    <form id="subject-form">
      <label>Subject Code</label>
      <input name="code" placeholder="CS401" required />
      <label>Course Name</label>
      <input name="name" placeholder="Natural Language Processing" required />
      <label>Term (optional)</label>
      <input name="term" placeholder="Fall 2026" />
      <button type="submit">Add Subject</button>
      <span id="subject-status" class="status-msg"></span>
    </form>
    <h3>Registered Courses</h3>
    <ul>{subj_cards}</ul>
  </div>

  <div class="card">
    <h2>Upload Course Material (.pdf, .pptx, .docx)</h2>
    <form id="upload-form">
      <label>Subject</label>
      <select name="subject_code" required>{subj_options}</select>
      <label>File</label>
      <input type="file" name="file" accept=".pdf,.pptx,.docx" required />
      <label>Document Type</label>
      <select name="doc_type">
        <option value="slides">slides</option>
        <option value="textbook">textbook</option>
        <option value="notes">notes</option>
        <option value="lab">lab</option>
        <option value="paper">paper</option>
      </select>
      <label>Document Order</label>
      <input type="number" name="doc_order" value="1" min="0" />
      <button type="submit">Upload &amp; Ingest</button>
      <span id="upload-status" class="status-msg"></span>
    </form>
  </div>
</div>

<div class="card">
  <h2>Ingested Documents &amp; Slide Inspector</h2>
  <table class="doc-list">
    <thead>
      <tr><th>Course</th><th>Title</th><th>Unit</th><th>Type</th><th>Pages</th><th>Status</th></tr>
    </thead>
    <tbody>{doc_rows}</tbody>
  </table>
</div>

<script>
document.getElementById('subject-form').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const fd = new FormData(e.target);
  const res = await fetch('/api/subjects', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{
      code: fd.get('code'), name: fd.get('name'), term: fd.get('term') || null
    }})
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ document.getElementById('subject-status').textContent = await res.text(); }}
}});

document.getElementById('upload-form').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const statusEl = document.getElementById('upload-status');
  statusEl.textContent = 'Ingesting...';
  const fd = new FormData(e.target);
  const res = await fetch('/api/documents/upload', {{ method: 'POST', body: fd }});
  if (res.ok) {{
    const data = await res.json();
    window.location.href = '/ui/documents/' + data.document_id;
  }} else {{
    statusEl.textContent = await res.text();
  }}
}});
</script>
"""
    return _layout("Library", body)


@router.get("/ui/documents/{document_id}", response_class=HTMLResponse)
def slide_inspector(
    document_id: uuid.UUID,
    container: ContainerDep,
) -> HTMLResponse:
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

        page_cards: list[str] = []
        for page in sorted(doc.pages, key=lambda p: p.page_number):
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
<div class="card">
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
<div class="card" style="display:flex; justify-content:space-between;
  align-items:center; flex-wrap:wrap; gap:12px;">
  <div>
    <h1 style="margin-bottom:4px;">{_esc(doc.title)}</h1>
    <div>
      <span class="badge">{_esc(doc.subject.code)}</span>
      <span class="badge">{_esc(doc.doc_type)}</span>
      <span class="badge">{doc.total_pages} pages</span>
      <span class="badge">{_esc(doc.ingestion_status)}</span>
    </div>
  </div>
  <div>
    <button class="secondary" id="reprocess-btn">Reprocess Document</button>
    <a href="/" style="margin-left:12px;">&larr; Back to Library</a>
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

document.getElementById('reprocess-btn').addEventListener('click', async () => {{
  const btn = document.getElementById('reprocess-btn');
  btn.textContent = 'Reprocessing...';
  const res = await fetch('/api/documents/{doc.id}/reprocess', {{ method: 'POST' }});
  if (res.ok) {{ location.reload(); }}
  else {{ btn.textContent = 'Failed'; alert(await res.text()); }}
}});
</script>
"""
    return _layout(doc.title, body)
