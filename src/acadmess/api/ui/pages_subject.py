"""Dedicated Subject Detail view (/ui/subjects/{subject_id}) showing units and materials."""

import uuid

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import PortalUiDep
from acadmess.api.ui.components import esc, render_app_shell
from acadmess.api.ui.data import PortalSnapshot, is_doc_published, load_portal_snapshot
from acadmess.api.ui.icons import icon_book, icon_layers, icon_plus, icon_upload
from acadmess.api.ui.pages_portal import _MATERIALS_FILTER_JS, _render_materials_card
from acadmess.api.ui.security import json_for_html_script
from acadmess.db.models import CourseUnit, Document, Subject

router = APIRouter(tags=["subject-ui"])


@router.get("/ui/subjects/{subject_id}", response_class=HTMLResponse)
def subject_detail_page(
    subject_id: uuid.UUID,
    ctx: PortalUiDep,
) -> HTMLResponse:
    snap = load_portal_snapshot(ctx)
    with ctx.container.session_provider() as session:
        subj = session.scalar(
            select(Subject)
            .options(selectinload(Subject.units))
            .where(Subject.id == subject_id)
        )
        if subj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Subject {subject_id} not found.",
            )
        ctx.assert_subject_access(subj, write=False)

        units = list(
            session.scalars(
                select(CourseUnit)
                .where(CourseUnit.subject_id == subj.id)
                .order_by(CourseUnit.unit_order.asc())
            ).all()
        )
        if not units and getattr(subj, "units", None):
            units = sorted(subj.units, key=lambda u: u.unit_order)

        doc_stmt = (
            select(Document)
            .options(selectinload(Document.subject), selectinload(Document.unit))
            .where(Document.subject_id == subj.id)
            .order_by(Document.doc_order.asc(), Document.created_at.desc())
        )
        if not ctx.include_unpublished:
            doc_stmt = doc_stmt.where(Document.is_published.is_(True))
        subj_docs = list(session.scalars(doc_stmt).all())

    scoped_snap = PortalSnapshot(
        subjects=snap.subjects,
        units=units,
        offerings=snap.offerings,
        docs=subj_docs,
        quota=snap.quota,
        units_by_subj=snap.units_by_subj,
        docs_by_subj=snap.docs_by_subj,
        offerings_by_subj=snap.offerings_by_subj,
        subject_options_html=snap.subject_options_html,
        units_map=snap.units_map,
        doc_versions=snap.doc_versions,
        default_uni=snap.default_uni,
        uni_readonly=snap.uni_readonly,
    )

    offs = snap.offerings_by_subj.get(subj.id, [])
    sem_pills = "".join(
        f'<span class="badge type">{esc(o.program)} Sem {o.semester} '
        f'({"Elective" if o.is_elective else "Core"})</span>'
        for o in offs
    )

    actions: list[str] = []
    if (
        ctx.can_edit_courses
        and ctx.active_workspace is not None
        and ctx.active_workspace.kind == "personal"
    ):
        latest_by_group = {}
        for doc in subj_docs:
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
            publish_label = (
                "Publish to ChatGPT" if publish_target else "Unpublish from ChatGPT"
            )
            doc_ids = esc(json_for_html_script([str(doc.id) for doc in latest_docs]))
            actions.append(
                f'<button type="button" class="btn btn-outline" '
                f'data-document-ids="{doc_ids}" '
                f'data-publish-target="{"true" if publish_target else "false"}" '
                f'onclick="toggleSubjectPublished(this)">{publish_label}</button>'
            )
    if ctx.can_edit_courses:
        actions.append(
            f'<button type="button" class="btn btn-primary" '
            f'data-subject-code="{esc(subj.code)}" '
            f'data-university="{esc(subj.university)}" '
            f'onclick="openUploadModalFromEl(this)">'
            f"{icon_upload(15)}<span>Upload to {esc(subj.code)}</span></button>"
        )
        actions.append(
            f'<button type="button" class="btn btn-outline" '
            f'onclick="openModal(\'unit-modal\')">'
            f"{icon_plus(15)}<span>Add Unit</span></button>"
        )
    actions.append('<a class="btn btn-outline" href="/ui/subjects">&larr; All Subjects</a>')

    docs_by_unit: dict[uuid.UUID, int] = {}
    for d in subj_docs:
        if d.unit_id is not None:
            docs_by_unit[d.unit_id] = docs_by_unit.get(d.unit_id, 0) + 1

    unit_rows = "".join(
        f"<tr>"
        f"<td><span class='badge ver'>Unit {u.unit_order}</span></td>"
        f"<td><strong>{esc(u.title)}</strong></td>"
        f"<td style='color:var(--muted);'>{esc(u.summary or '—')}</td>"
        f"<td>{docs_by_unit.get(u.id, 0)} docs</td>"
        f"</tr>"
        for u in units
    ) or (
        "<tr><td colspan='4' style='text-align:center;color:var(--muted);padding:18px;'>"
        "No study units defined yet.</td></tr>"
    )

    unit_modal = ""
    if ctx.can_edit_courses:
        unit_modal = f"""
<div class="modal-backdrop" id="unit-modal">
  <div class="modal-card" style="max-width:440px;">
    <div class="modal-hdr">
      <h2 class="modal-title">Add Unit to {esc(subj.code)}</h2>
      <button type="button" class="icon-btn" onclick="closeModal('unit-modal')">&times;</button>
    </div>
    <form id="subject-unit-form">
      <label class="form-label">Unit Number</label>
      <input class="form-input" type="number" name="unit_order" value="{len(units) + 1}"
        min="1" required />
      <label class="form-label">Unit Title</label>
      <input class="form-input" name="title"
        placeholder="Foundations &amp; Architecture" required />
      <label class="form-label">Summary (optional)</label>
      <textarea class="form-textarea" name="summary" rows="2"></textarea>
      <div style="display:flex;align-items:center;gap:10px;margin-top:16px;">
        <button type="submit" class="btn btn-primary">Create Unit</button>
        <button type="button" class="btn btn-outline"
          onclick="closeModal('unit-modal')">Cancel</button>
        <span id="unit-modal-status" class="status-msg"></span>
      </div>
    </form>
  </div>
</div>"""

    add_unit_link = (
        '<button type="button" class="text-action" onclick="openModal(\'unit-modal\')">'
        "+ Add Unit</button>"
        if ctx.can_edit_courses
        else ""
    )
    body_html = f"""
<div style="font-size:0.83rem;color:var(--muted);margin-bottom:10px;">
  <a href="/ui/subjects" style="color:var(--accent);font-weight:600;">Subjects</a>
  <span> / {esc(subj.code)}</span>
</div>
<div class="hero-row">
  <div style="display:flex;align-items:flex-start;gap:14px;">
    <div class="stat-ico ico-blue" style="width:46px;height:46px;">{icon_book(22)}</div>
    <div>
      <h1 class="hero-title">{esc(subj.code)} &mdash; {esc(subj.name)}</h1>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:4px;">
        <span class="badge">{esc(subj.university)}</span>
        {f'<span class="badge">{esc(subj.term)}</span>' if subj.term else ''}
        {sem_pills}
      </div>
    </div>
  </div>
  <div class="cta-row">{"".join(actions)}</div>
</div>

<div class="card card-pad">
  <div class="section-hdr" style="margin-bottom:10px;">
    <h2 class="section-title" style="display:flex;align-items:center;gap:8px;">
      {icon_layers(17)} <span>Course Units ({len(units)})</span>
    </h2>
    {add_unit_link}
  </div>
  <div style="overflow-x:auto;">
    <table class="data-table">
      <thead><tr><th>Order</th><th>Title</th><th>Summary</th><th>Materials</th></tr></thead>
      <tbody>{unit_rows}</tbody>
    </table>
  </div>
</div>

{_render_materials_card(
    ctx,
    scoped_snap,
    title=f"Subject Materials ({len(subj_docs)})",
    show_status_filter=ctx.include_unpublished,
)}
{unit_modal}
"""

    unit_js = _MATERIALS_FILTER_JS + f"""
document.getElementById('subject-unit-form')?.addEventListener('submit', async (e) => {{
  e.preventDefault();
  const st = document.getElementById('unit-modal-status');
  const fd = new FormData(e.target);
  const url = '/api/subjects/' + encodeURIComponent({json_for_html_script(subj.code)})
    + '/units?university=' + encodeURIComponent({json_for_html_script(subj.university)});
  const res = await fetch(url, {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{
      unit_order: Number(fd.get('unit_order')),
      title: fd.get('title'),
      summary: fd.get('summary') || null
    }})
  }});
  if (res.ok) location.reload();
  else {{ st.classList.add('err'); st.textContent = await res.text(); }}
}});"""

    html_doc = render_app_shell(
        ctx,
        title=f"{subj.code} — {subj.name}",
        active_nav="subjects",
        body_html=body_html,
        quota=snap.quota,
        units_map=snap.units_map,
        doc_versions=snap.doc_versions,
        subject_options_html=snap.subject_options_html,
        default_uni=snap.default_uni,
        uni_readonly=snap.uni_readonly,
        extra_script=unit_js,
    )
    return HTMLResponse(content=html_doc)
