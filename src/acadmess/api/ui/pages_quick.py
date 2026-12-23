"""Quick Upload UI pages (/ui/quick and /ui/quick/{doc_id})."""

# HTML and JavaScript templates are intentionally kept as readable markup.
# ruff: noqa: E501

import uuid
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import PortalUiDep
from acadmess.api.ui.components import esc, fmt_date, render_app_shell
from acadmess.api.ui.data import load_portal_snapshot
from acadmess.api.ui.icons import file_ext_badge, icon_check, icon_upload
from acadmess.db.models import QuickDocument

router = APIRouter(tags=["quick-ui"])


@router.get("/ui/quick", response_class=HTMLResponse)
def quick_upload_page(
    ctx: PortalUiDep,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=12, ge=5, le=50),
) -> HTMLResponse:
    snap = load_portal_snapshot(ctx)
    with ctx.container.session_provider() as session:
        stmt = select(QuickDocument).order_by(QuickDocument.created_at.desc())
        if ctx.active_workspace_id is not None:
            stmt = stmt.where(QuickDocument.workspace_id == ctx.active_workspace_id)
        if not ctx.include_unpublished:
            stmt = stmt.where(QuickDocument.is_published.is_(True))
        all_docs = list(session.scalars(stmt).all())

    total_docs = len(all_docs)
    total_pages = max(1, (total_docs + per_page - 1) // per_page)
    current_page = min(max(1, page), total_pages)
    start_idx = (current_page - 1) * per_page
    end_idx = min(start_idx + per_page, total_docs)
    docs_slice = all_docs[start_idx:end_idx]

    rows: list[str] = []
    for doc in docs_slice:
        if doc.ingestion_status == "failed":
            status_pill = '<span class="badge draft">Failed</span>'
        elif doc.ingestion_status in {"queued", "processing"}:
            status_pill = '<span class="badge type">Processing</span>'
        elif doc.is_published:
            status_pill = f'<span class="badge pub">{icon_check(11)} Published</span>'
        else:
            status_pill = '<span class="badge draft">Draft</span>'

        next_pub = "false" if doc.is_published else "true"
        pub_label = "Unpublish" if doc.is_published else "Publish"
        rows.append(
            f"""
<tr>
  <td>
    <div style="display:flex;align-items:center;gap:10px;">
      {file_ext_badge(doc.source_filename)}
      <div style="min-width:0;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <a href="/ui/quick/{doc.id}" style="font-weight:650;" id="qdoc-title-{doc.id}">{esc(doc.title)}</a>
          <button type="button" class="text-action" style="font-size:0.76rem;"
            data-doc-id="{doc.id}" data-doc-title="{esc(doc.title)}"
            onclick="renameQuickDoc(this)">Rename</button>
        </div>
        <div style="font-size:0.76rem;color:var(--muted);">{esc(doc.source_filename)}</div>
      </div>
    </div>
  </td>
  <td><span class="badge ver">{esc(doc.file_ext.lstrip('.').upper())}</span></td>
  <td>{doc.total_pages}</td>
  <td>{status_pill}</td>
  <td style="color:var(--muted);font-size:0.83rem;">{esc(fmt_date(doc.created_at))}</td>
  <td style="text-align:right;">
    <div style="display:inline-flex;align-items:center;gap:6px;">
      <a class="btn btn-outline btn-sm" href="/ui/quick/{doc.id}">View</a>
      <button type="button" class="btn btn-outline btn-sm"
        onclick="toggleQuickPublish('{doc.id}', {next_pub})">{pub_label}</button>
      <button type="button" class="btn btn-outline btn-sm btn-quiet-danger"
        data-doc-id="{doc.id}" data-doc-title="{esc(doc.title)}"
        onclick="deleteQuickDoc(this)">Delete</button>
    </div>
  </td>
</tr>"""
        )

    tbody = "".join(rows) if rows else (
        "<tr><td colspan='6' style='text-align:center;color:var(--muted);padding:28px;'>"
        "No quick documents uploaded yet. Drop a paper, report, notebook, or image above."
        "</td></tr>"
    )

    pagination_html = ""
    if total_docs > 0:
        showing_text = f"Showing {start_idx + 1}&ndash;{end_idx} of {total_docs}"
        controls = ""
        if total_pages > 1:
            prev_cls = "page-btn disabled" if current_page <= 1 else "page-btn"
            next_cls = "page-btn disabled" if current_page >= total_pages else "page-btn"
            prev_href = f"/ui/quick?{urlencode({'page': max(1, current_page - 1), 'per_page': per_page})}"
            next_href = f"/ui/quick?{urlencode({'page': min(total_pages, current_page + 1), 'per_page': per_page})}"
            controls = (
                f'<div class="pagination-controls">'
                f'<a class="{prev_cls}" href="{prev_href}">&larr; Prev</a>'
                f'<a class="{next_cls}" href="{next_href}">Next &rarr;</a>'
                f"</div>"
            )
        pagination_html = (
            f'<div style="padding:0 16px 14px;">'
            f'<div class="pagination-bar">'
            f'<span class="pagination-meta">{showing_text}</span>'
            f"{controls}</div></div>"
        )

    body_html = f"""
<div class="hero-row">
  <div>
    <h1 class="hero-title">Quick Upload</h1>
  </div>
  <div class="quick-flow">
    <span>Upload</span><span>&rarr;</span><span>Process</span><span>&rarr;</span><span>Ask questions</span>
  </div>
</div>

<div class="card card-pad">
  <form id="quick-upload-form">
    <div class="dropzone" id="quick-dropzone">
      <input type="file" id="quick-file-input" name="file" accept=".pdf,.pptx,.docx,.ipynb,.png,.jpg,.jpeg,.webp" required />
      <div style="color:var(--accent);margin-bottom:6px;">{icon_upload(24)}</div>
      <div style="font-weight:700;font-size:0.95rem;" id="quick-dropzone-label">
        Drop PDF, PPTX, DOCX, .ipynb, or Image here, or click to browse
      </div>
      <div style="font-size:0.8rem;color:var(--muted);margin-top:4px;">
        Direct-read mode &mdash; no vector store or subjects required
      </div>
    </div>

    <div style="margin-top:14px;">
      <label class="form-label" for="quick-title-input">Document Name (auto-filled from filename, editable)</label>
      <input class="form-input" id="quick-title-input" name="title" type="text"
        placeholder="Select a file to auto-fill its name..." required />
    </div>

    <div class="upload-options-row">
      <label class="opt-pill">
        <input class="opt-pill-input" type="checkbox" name="is_published" id="quick-publish" checked />
        <span class="opt-pill-btn">Publish</span>
        <span class="opt-pill-tip">Make this document readable by connected AI assistants right away.</span>
      </label>
      <label class="opt-pill">
        <input class="opt-pill-input" type="checkbox" name="text_only" id="quick-text-only" />
        <span class="opt-pill-btn">Text only</span>
        <span class="opt-pill-tip">Fastest extraction for text-heavy PDFs. Slides and figures won&apos;t be rendered.</span>
      </label>
      <label class="opt-pill">
        <input class="opt-pill-input" type="checkbox" name="deep_extraction" id="quick-deep" />
        <span class="opt-pill-btn">Deep extraction</span>
        <span class="opt-pill-tip">Extracts complex layouts, tables, diagrams, and equations (slower).</span>
      </label>
      <label class="opt-pill">
        <input class="opt-pill-input" type="checkbox" name="include_outputs" id="quick-include-outputs" checked />
        <span class="opt-pill-btn">Include outputs</span>
        <span class="opt-pill-tip">For .ipynb notebooks: extract cell outputs, tables, and plots.</span>
      </label>
    </div>

    <div style="margin-top:16px;display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
      <button type="submit" class="btn btn-primary" id="quick-submit-btn">Upload &amp; Process</button>
      <button type="button" class="btn btn-outline btn-quiet-danger" id="quick-cancel-btn" style="display:none;" onclick="cancelQuickUpload()">Cancel Upload</button>
      <span id="quick-upload-status" class="status-msg" role="status" aria-live="polite"></span>
    </div>
    <div id="quick-progress-wrap" class="bg-jobs-banner" hidden style="margin-top:14px;margin-bottom:0;">
      <div class="bg-jobs-top">
        <span id="quick-progress-title">Reading your file...</span>
      </div>
      <div class="bg-jobs-track"><div id="quick-progress-fill" class="bg-jobs-fill is-indeterminate"></div></div>
    </div>
  </form>
</div>

<div class="section-hdr">
  <h2 class="section-title" id="quick-docs-heading" data-total="{total_docs}">Quick Documents ({total_docs})</h2>
</div>
<div class="card card-pad" style="padding:0;overflow:hidden;">
  <div style="overflow-x:auto;">
    <table class="data-table">
      <thead>
        <tr>
          <th>Name</th><th>Type</th><th>Pages</th><th>Status</th><th>Uploaded</th><th style="text-align:right;"></th>
        </tr>
      </thead>
      <tbody id="quick-docs-tbody">{tbody}</tbody>
    </table>
  </div>
  {pagination_html}
</div>
"""

    quick_js = """
const quickDrop = document.getElementById('quick-dropzone');
const quickFile = document.getElementById('quick-file-input');
const quickTitle = document.getElementById('quick-title-input');
const quickLabel = document.getElementById('quick-dropzone-label');

function setQuickSelectedFile(file) {
  if (!file) return;
  if (quickLabel) quickLabel.textContent = 'Selected: ' + file.name + ' (' + (file.size / (1024 * 1024)).toFixed(2) + ' MB)';
  if (quickTitle) {
    const stem = file.name.replace(/\\.[^/.]+$/, '');
    quickTitle.value = stem || file.name;
  }
}

if (quickDrop && quickFile) {
  quickDrop.addEventListener('click', () => quickFile.click());
  quickFile.addEventListener('change', () => setQuickSelectedFile(quickFile.files?.[0]));
  quickDrop.addEventListener('dragover', (e) => { e.preventDefault(); quickDrop.classList.add('dragover'); });
  quickDrop.addEventListener('dragleave', () => quickDrop.classList.remove('dragover'));
  quickDrop.addEventListener('drop', (e) => {
    e.preventDefault();
    quickDrop.classList.remove('dragover');
    const f = e.dataTransfer?.files?.[0];
    if (f && /\\.(pdf|pptx|docx|ipynb|png|jpe?g|webp)$/i.test(f.name)) {
      const dt = new DataTransfer();
      dt.items.add(f);
      quickFile.files = dt.files;
      setQuickSelectedFile(f);
    }
  });
}

function escapeHtmlQuick(str) {
  return String(str || '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[ch]));
}

function buildQuickDocRowHtml(doc) {
  const safeId = escapeHtmlQuick(doc.id);
  const safeTitle = escapeHtmlQuick(doc.title || 'Document');
  const safeFile = escapeHtmlQuick(doc.source_filename || '');
  const ext = String(doc.file_ext || '').replace(/^\\./, '').toUpperCase() || 'FILE';
  const isPub = Boolean(doc.is_published);
  const statusPill = doc.ingestion_status === 'failed'
    ? '<span class="badge draft">Failed</span>'
    : (doc.ingestion_status === 'queued' || doc.ingestion_status === 'processing')
      ? '<span class="badge type">Preparing</span>'
      : isPub
        ? '<span class="badge pub">Published</span>'
        : '<span class="badge draft">Draft</span>';
  const nextPub = isPub ? 'false' : 'true';
  const pubLabel = isPub ? 'Unpublish' : 'Publish';
  const dateLabel = doc.created_at
    ? new Date(doc.created_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
    : 'Just now';
  return (
    '<tr id="qdoc-row-' + safeId + '">' +
      '<td><div style="min-width:0;">' +
        '<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">' +
          '<a href="/ui/quick/' + safeId + '" style="font-weight:650;" id="qdoc-title-' + safeId + '">' + safeTitle + '</a>' +
          '<button type="button" class="text-action" style="font-size:0.76rem;" data-doc-id="' + safeId + '" data-doc-title="' + safeTitle + '" onclick="renameQuickDoc(this)">Rename</button>' +
        '</div>' +
        '<div style="font-size:0.76rem;color:var(--muted);">' + safeFile + '</div>' +
      '</div></td>' +
      '<td><span class="badge ver">' + escapeHtmlQuick(ext) + '</span></td>' +
      '<td>' + Number(doc.total_pages || 0) + '</td>' +
      '<td>' + statusPill + '</td>' +
      '<td style="color:var(--muted);font-size:0.83rem;">' + escapeHtmlQuick(dateLabel) + '</td>' +
      '<td style="text-align:right;"><div style="display:inline-flex;align-items:center;gap:6px;">' +
        '<a class="btn btn-outline btn-sm" href="/ui/quick/' + safeId + '">View</a>' +
        '<button type="button" class="btn btn-outline btn-sm" onclick="toggleQuickPublish(\\'' + safeId + '\\', ' + nextPub + ')">' + pubLabel + '</button>' +
        '<button type="button" class="btn btn-outline btn-sm btn-quiet-danger" data-doc-id="' + safeId + '" data-doc-title="' + safeTitle + '" onclick="deleteQuickDoc(this)">Delete</button>' +
      '</div></td>' +
    '</tr>'
  );
}

let _quickUploadCtrl = null;
function cancelQuickUpload() {
  if (_quickUploadCtrl) {
    _quickUploadCtrl.abort();
    _quickUploadCtrl = null;
  }
  const st = document.getElementById('quick-upload-status');
  const btn = document.getElementById('quick-submit-btn');
  const cancelBtn = document.getElementById('quick-cancel-btn');
  const progWrap = document.getElementById('quick-progress-wrap');
  document.getElementById('qdoc-temp-row')?.remove();
  if (progWrap) progWrap.hidden = true;
  if (st) { st.classList.add('err'); st.textContent = 'Upload cancelled.'; }
  if (btn) btn.disabled = false;
  if (cancelBtn) cancelBtn.style.display = 'none';
}

document.getElementById('quick-upload-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const st = document.getElementById('quick-upload-status');
  const btn = document.getElementById('quick-submit-btn');
  const cancelBtn = document.getElementById('quick-cancel-btn');
  const progWrap = document.getElementById('quick-progress-wrap');
  const progTitle = document.getElementById('quick-progress-title');
  const progFill = document.getElementById('quick-progress-fill');
  const tbody = document.getElementById('quick-docs-tbody');
  const headingEl = document.getElementById('quick-docs-heading');
  const f = quickFile?.files?.[0];
  if (!f) {
    if (st) { st.classList.add('err'); st.textContent = 'Select a file first.'; }
    return;
  }
  const chosenTitle = (quickTitle?.value || '').trim() || f.name.replace(/\\.[^/.]+$/, '');
  const chosenExt = (f.name.split('.').pop() || 'FILE').toUpperCase();
  _quickUploadCtrl = new AbortController();
  if (btn) btn.disabled = true;
  if (cancelBtn) cancelBtn.style.display = 'inline-flex';
  if (st) { st.classList.remove('err'); st.textContent = ''; }
  if (progWrap) {
    progWrap.hidden = false;
    progWrap.classList.remove('is-done');
    if (progTitle) progTitle.textContent = 'Reading ' + chosenTitle + '...';
    if (progFill) { progFill.classList.add('is-indeterminate'); progFill.style.width = '45%'; }
  }

  // Show an immediate row in the table while uploading/reading.
  document.getElementById('qdoc-temp-row')?.remove();
  if (tbody) {
    const emptyRow = tbody.querySelector('td[colspan="6"]')?.closest('tr');
    if (emptyRow) emptyRow.remove();
    const tr = document.createElement('tr');
    tr.id = 'qdoc-temp-row';
    tr.innerHTML =
      '<td><div style="font-weight:650;">' + escapeHtmlQuick(chosenTitle) + '</div>' +
      '<div style="font-size:0.76rem;color:var(--muted);">' + escapeHtmlQuick(f.name) + '</div></td>' +
      '<td><span class="badge ver">' + escapeHtmlQuick(chosenExt) + '</span></td>' +
      '<td>&mdash;</td>' +
      '<td><span class="badge type">Preparing</span></td>' +
      '<td style="color:var(--muted);font-size:0.83rem;">Just now</td>' +
      '<td style="text-align:right;color:var(--muted);font-size:0.8rem;">Working...</td>';
    tbody.prepend(tr);
  }

  const fd = new FormData();
  fd.set('file', f);
  fd.set('title', chosenTitle);
  fd.set('is_published', document.getElementById('quick-publish')?.checked ? 'true' : 'false');
  fd.set('parse_images', document.getElementById('quick-text-only')?.checked ? 'false' : 'true');
  fd.set('deep_extraction', document.getElementById('quick-deep')?.checked ? 'true' : 'false');
  fd.set('include_outputs', document.getElementById('quick-include-outputs')?.checked ? 'true' : 'false');
  try {
    const res = await fetch('/api/quick/upload', { method: 'POST', body: fd, signal: _quickUploadCtrl.signal });
    if (res.ok) {
      const created = await res.json();
      const tempRow = document.getElementById('qdoc-temp-row');
      if (tempRow) {
        tempRow.outerHTML = buildQuickDocRowHtml(created);
      } else if (tbody) {
        tbody.insertAdjacentHTML('afterbegin', buildQuickDocRowHtml(created));
      }
      if (headingEl) {
        const nextTotal = Number(headingEl.dataset.total || '0') + 1;
        headingEl.dataset.total = String(nextTotal);
        headingEl.textContent = 'Quick Documents (' + nextTotal + ')';
      }
      if (progWrap) {
        progWrap.classList.add('is-done');
        if (progTitle) progTitle.textContent = 'Ready! Added to Quick Documents.';
        if (progFill) { progFill.classList.remove('is-indeterminate'); progFill.style.width = '100%'; }
        window.setTimeout(() => { if (progWrap) progWrap.hidden = true; }, 2200);
      }
      e.target.reset();
      const pubEl = document.getElementById('quick-publish');
      const outEl = document.getElementById('quick-include-outputs');
      if (pubEl) pubEl.checked = true;
      if (outEl) outEl.checked = true;
      if (quickLabel) quickLabel.textContent = 'Drop PDF, PPTX, DOCX, .ipynb, or Image here, or click to browse';
      return;
    }
    document.getElementById('qdoc-temp-row')?.remove();
    if (progWrap) progWrap.hidden = true;
    const rawErr = await res.text();
    let msg = rawErr || 'Upload failed.';
    try {
      const parsed = JSON.parse(rawErr);
      if (parsed && parsed.detail) msg = String(parsed.detail);
    } catch (_) {}
    if (st) { st.classList.add('err'); st.textContent = msg; }
  } catch (err) {
    if (err && err.name === 'AbortError') return;
    document.getElementById('qdoc-temp-row')?.remove();
    if (progWrap) progWrap.hidden = true;
    if (st) { st.classList.add('err'); st.textContent = 'Upload failed. Please try again.'; }
  } finally {
    _quickUploadCtrl = null;
    if (btn) btn.disabled = false;
    if (cancelBtn) cancelBtn.style.display = 'none';
  }
});

async function renameQuickDoc(button) {
  const id = button.dataset.docId;
  const current = button.dataset.docTitle || '';
  const next = window.prompt('Rename document:', current);
  if (!next || !next.trim() || next.trim() === current) return;
  const res = await fetch('/api/quick/' + encodeURIComponent(id), {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: next.trim() }),
  });
  if (res.ok) location.reload();
  else alert(await res.text());
}

async function toggleQuickPublish(id, nextPub) {
  const res = await fetch('/api/quick/' + encodeURIComponent(id), {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ is_published: nextPub }),
  });
  if (res.ok) location.reload();
  else alert(await res.text());
}

async function deleteQuickDoc(button) {
  const id = button.dataset.docId;
  const title = button.dataset.docTitle || 'this document';
  if (!window.confirm('Delete "' + title + '"?')) return;
  const res = await fetch('/api/quick/' + encodeURIComponent(id), { method: 'DELETE' });
  if (res.ok) location.reload();
  else alert(await res.text());
}
"""

    html_doc = render_app_shell(
        ctx,
        title="Quick Upload",
        active_nav="quick",
        body_html=body_html,
        quota=snap.quota,
        units_map=snap.units_map,
        doc_versions=snap.doc_versions,
        subject_options_html=snap.subject_options_html,
        default_uni=snap.default_uni,
        uni_readonly=snap.uni_readonly,
        extra_script=quick_js,
    )
    return HTMLResponse(content=html_doc, headers={"Cache-Control": "no-store"})


@router.get("/ui/quick/{doc_id}", response_class=HTMLResponse)
def quick_document_inspector(doc_id: uuid.UUID, ctx: PortalUiDep) -> HTMLResponse:
    snap = load_portal_snapshot(ctx)
    with ctx.container.session_provider() as session:
        doc = session.scalar(
            select(QuickDocument)
            .options(selectinload(QuickDocument.pages))
            .where(QuickDocument.id == doc_id)
        )
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Quick document {doc_id} not found.",
            )
        if ctx.active_workspace_id is not None and doc.workspace_id != ctx.active_workspace_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        pages = sorted(doc.pages, key=lambda p: p.page_number)

        page_cards: list[str] = []
        for p in pages:
            img_html = (
                f'<img class="slide-img" style="cursor:zoom-in;" '
                f'src="/api/quick/{doc.id}/pages/{p.page_number}/image" '
                f'alt="{esc(p.label or f"Page {p.page_number}")}" '
                f'onclick="openGuideLightbox(this.src, this.alt)" />'
                if p.rendered_image_key
                else '<p class="badge">No image for this section.</p>'
            )
            assets_list = (p.metadata_json or {}).get("assets", [])
            crops_html = ""
            if assets_list:
                crop_items_list: list[str] = []
                for a in assets_list:
                    if not isinstance(a, dict):
                        continue
                    a_idx = int(a.get("asset_index", 0))
                    a_type = str(a.get("asset_type", "figure")).title()
                    a_title = f" &mdash; {esc(a['title'])}" if a.get("title") else ""
                    crop_items_list.append(
                        f'<div style="margin-top:10px;padding:10px;border:1px solid var(--border);'
                        f'border-radius:var(--radius-sm);background:var(--surface-subtle);">'
                        f'<div style="font-size:0.78rem;font-weight:700;margin-bottom:6px;">'
                        f"Extracted {esc(a_type)} #{a_idx + 1}{a_title}"
                        f"</div>"
                        f'<img class="crop-img" style="cursor:zoom-in;" '
                        f'src="/api/quick/{doc.id}/pages/{p.page_number}/assets/{a_idx}/image" '
                        f'alt="Extracted figure" onclick="openGuideLightbox(this.src, this.alt)" />'
                        f"</div>"
                    )
                crops_html = f'<div style="margin-top:12px;">{"".join(crop_items_list)}</div>'

            page_cards.append(
                f"""
<div class="card card-pad" id="qpage-{p.page_number}">
  <div style="margin-bottom:12px;display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
    <span class="badge ver">Page {p.page_number}</span>
    <strong>{esc(p.label or f'Page {p.page_number}')}</strong>
  </div>
  <div class="slide-split">
    <div>{img_html}{crops_html}</div>
    <div>
      <h4 style="margin-top:0;">Extracted Content</h4>
      <pre class="code-block">{esc(p.clean_markdown or p.raw_text)}</pre>
    </div>
  </div>
</div>"""
            )

    body_html = f"""
<div style="font-size:0.83rem;color:var(--muted);margin-bottom:10px;">
  <a href="/ui/quick" style="color:var(--accent);font-weight:600;">Quick Upload</a>
  <span> / {esc(doc.title)}</span>
</div>
<div class="card card-pad">
  <div class="hero-row" style="margin-bottom:0;">
    <div>
      <h1 class="hero-title">{esc(doc.title)}</h1>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;">
        <span class="badge ver">{esc(doc.file_ext.lstrip('.').upper())}</span>
        <span class="badge">{doc.total_pages} pages</span>
        <span class="badge">{esc(doc.source_filename)}</span>
      </div>
    </div>
    <div class="cta-row">
      <a class="btn btn-outline btn-sm" href="/ui/quick">&larr; Back</a>
      <button type="button" class="btn btn-outline btn-sm btn-quiet-danger"
        data-doc-id="{doc.id}" data-doc-title="{esc(doc.title)}"
        onclick="deleteQuickAndBack(this)">Delete</button>
    </div>
  </div>
</div>
{"".join(page_cards)}
"""
    js = """
async function deleteQuickAndBack(button) {
  const id = button.dataset.docId;
  const title = button.dataset.docTitle || 'this document';
  if (!window.confirm('Delete "' + title + '"?')) return;
  const res = await fetch('/api/quick/' + encodeURIComponent(id), { method: 'DELETE' });
  if (res.ok) window.location.href = '/ui/quick';
  else alert(await res.text());
}
"""
    html_doc = render_app_shell(
        ctx,
        title=doc.title,
        active_nav="quick",
        body_html=body_html,
        quota=snap.quota,
        units_map=snap.units_map,
        doc_versions=snap.doc_versions,
        subject_options_html=snap.subject_options_html,
        default_uni=snap.default_uni,
        uni_readonly=snap.uni_readonly,
        extra_script=js,
    )
    return HTMLResponse(content=html_doc, headers={"Cache-Control": "no-store"})
