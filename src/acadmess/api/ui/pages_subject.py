"""Dedicated Subject Detail view (/ui/subjects/{subject_id}) showing units and materials."""

import uuid

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import PortalUiDep
from acadmess.api.ui.components import esc, render_app_shell
from acadmess.api.ui.data import PortalSnapshot, is_doc_published, load_portal_snapshot
from acadmess.api.ui.icons import icon_book, icon_upload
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
        docs=subj_docs,
        quota=snap.quota,
        units_by_subj=snap.units_by_subj,
        docs_by_subj=snap.docs_by_subj,
        subject_options_html=snap.subject_options_html,
        units_map=snap.units_map,
        doc_versions=snap.doc_versions,
        default_uni=snap.default_uni,
        uni_readonly=snap.uni_readonly,
    )

    sem_pills = ""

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
                "Publish to AI" if publish_target else "Unpublish"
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
            f"{icon_upload(15)}<span>Upload</span></button>"
        )
    actions.append('<a class="btn btn-outline" href="/app">&larr; Library</a>')

    body_html = f"""
<div style="font-size:0.83rem;color:var(--muted);margin-bottom:10px;">
  <a href="/app" style="color:var(--accent);font-weight:600;">Library</a>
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

{_render_materials_card(
    ctx,
    scoped_snap,
    title=f"Subject Materials ({len(subj_docs)})",
    show_status_filter=ctx.include_unpublished,
)}
"""

    html_doc = render_app_shell(
        ctx,
        title=f"{subj.code} — {subj.name}",
        active_nav="library",
        body_html=body_html,
        quota=snap.quota,
        units_map=snap.units_map,
        doc_versions=snap.doc_versions,
        subject_options_html=snap.subject_options_html,
        default_uni=snap.default_uni,
        uni_readonly=snap.uni_readonly,
        extra_script=_MATERIALS_FILTER_JS,
    )
    return HTMLResponse(content=html_doc)
