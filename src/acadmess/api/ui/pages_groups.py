"""Personal-Account native Study Group pages (/ui/groups and /ui/groups/{group_id})."""

# HTML and JavaScript templates keep their rendered lines readable in the browser.
# ruff: noqa: E501

import uuid
from collections import defaultdict

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import PortalUiDep
from acadmess.api.ui.components import esc, fmt_date
from acadmess.api.ui.data import load_portal_snapshot
from acadmess.api.ui.icons import (
    icon_check,
    icon_file,
    icon_link,
    icon_plus,
    icon_search,
    icon_users,
)
from acadmess.api.ui.pages_portal import _render_page
from acadmess.api.ui.security import json_for_html_script
from acadmess.db.models import (
    StudyGroupItem,
    StudyGroupJoinRequest,
    StudyGroupMember,
    User,
)

router = APIRouter(tags=["groups-ui"])


def _initials(name: str) -> str:
    parts = [part for part in name.strip().split() if part]
    return "".join(part[0] for part in parts[:2]).upper() or "?"


def _group_card(group, member, member_count: int, material_count: int) -> str:
    visibility = "Public" if group.is_public else "Private"
    role = "Leader" if member.role == "owner" else "Member"
    return f"""
<article class="card group-directory-card">
  <div class="group-card-main">
    <div class="group-card-mark" aria-hidden="true">{icon_users(19)}</div>
    <div class="group-card-copy">
      <h3><a href="/ui/groups/{group.id}">{esc(group.name)}</a></h3>
      <div class="group-card-meta">
        <span class="badge {'pub' if group.is_public else 'type'}">{visibility}</span>
        <span>{member_count} {'member' if member_count == 1 else 'members'}</span>
        <span>{material_count} {'material' if material_count == 1 else 'materials'}</span>
        <span>{role}</span>
      </div>
    </div>
  </div>
  <a class="btn btn-outline btn-sm" href="/ui/groups/{group.id}">Open group <span aria-hidden="true">→</span></a>
</article>"""


@router.get("/ui/groups", response_class=HTMLResponse)
def groups_directory_page(ctx: PortalUiDep) -> HTMLResponse:
    if ctx.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Auth required.")
    snap = load_portal_snapshot(ctx)
    with ctx.container.session_provider() as session:
        my_groups = ctx.container.group_service.list_user_groups(session, ctx.user.id)
        created_count = sum(member.role == "owner" for _, member in my_groups)
        joined_count = len(my_groups) - created_count
        material_count = 0
        cards: list[str] = []
        owner_group_ids = [group.id for group, member in my_groups if member.role == "owner"]
        for group, member in my_groups:
            members = session.scalars(
                select(StudyGroupMember).where(StudyGroupMember.group_id == group.id)
            ).all()
            items = session.scalars(
                select(StudyGroupItem).where(
                    StudyGroupItem.group_id == group.id,
                    StudyGroupItem.is_approved.is_(True),
                )
            ).all()
            material_count += len(items)
            cards.append(_group_card(group, member, len(members), len(items)))

        pending_count = 0
        if owner_group_ids:
            pending_count = len(
                session.scalars(
                    select(StudyGroupJoinRequest).where(
                        StudyGroupJoinRequest.group_id.in_(owner_group_ids),
                        StudyGroupJoinRequest.status == "pending",
                    )
                ).all()
            )

    empty_groups = f"""
<div class="group-empty-state">
  <div class="group-empty-icon">{icon_users(22)}</div>
  <h3>Your groups will show up here</h3>
  <p>Create a group for a course or join one with an invite code to start sharing materials.</p>
  <button type="button" class="btn btn-primary" onclick="openModal('create-group-modal')">Create a Study Group</button>
</div>"""
    your_groups = "".join(cards) or empty_groups

    body_html = f"""
<section class="groups-page" aria-labelledby="groups-title">
  <header class="groups-page-header">
    <div>
      <div class="groups-eyebrow">Personal Account</div>
      <h1 id="groups-title" class="hero-title">Study Groups</h1>
      <p class="hero-sub">Share selected course materials and study together, while the rest of your Personal Library stays yours.</p>
    </div>
    <div class="cta-row groups-primary-actions">
      <button type="button" class="btn btn-primary" onclick="openModal('create-group-modal')">{icon_plus(15)} Create Study Group</button>
      <button type="button" class="btn btn-outline" onclick="openModal('join-invite-modal')">{icon_link(15)} Join with Code</button>
    </div>
  </header>

  <section class="groups-kpis" aria-label="Study Group overview">
    <article class="card group-kpi"><span class="group-kpi-label">Groups created</span><strong>{created_count}<small> / {ctx.container.settings.max_groups_per_user}</small></strong><span class="group-kpi-foot">Your group limit</span></article>
    <article class="card group-kpi"><span class="group-kpi-label">Groups joined</span><strong>{joined_count}</strong><span class="group-kpi-foot">Groups you’re a member of</span></article>
    <article class="card group-kpi"><span class="group-kpi-label">Shared materials</span><strong>{material_count}</strong><span class="group-kpi-foot">Approved across your groups</span></article>
    <article class="card group-kpi"><span class="group-kpi-label">Pending requests</span><strong>{pending_count}</strong><span class="group-kpi-foot">Awaiting your review</span></article>
  </section>

  <section class="groups-section" aria-labelledby="your-groups-title">
    <div class="groups-section-heading">
      <div><h2 id="your-groups-title">Your Groups</h2><p>Groups you lead or have joined.</p></div>
      <span class="groups-count">{len(my_groups)}</span>
    </div>
    <div class="group-directory-list">{your_groups}</div>
  </section>

  <section class="groups-section discover-section" aria-labelledby="discover-title">
    <div class="groups-section-heading">
      <div><h2 id="discover-title">Discover Groups</h2><p>Find a group by name and join or request access.</p></div>
    </div>
    <label class="group-search-wrap" for="group-search-input">
      {icon_search(17)}
      <input class="form-input" id="group-search-input" type="search" placeholder="Search study groups" autocomplete="off" />
      <span class="group-search-hint">Press Enter to search</span>
    </label>
    <div id="group-search-results" class="group-discover-list" aria-live="polite">
      <div class="group-discover-empty">Loading discoverable groups…</div>
    </div>
  </section>
</section>"""

    groups_js = """
function renderDiscoverGroups(rows) {
  const box = document.getElementById('group-search-results');
  if (!box) return;
  if (!rows.length) {
    const empty = document.createElement('div');
    empty.className = 'group-discover-empty';
    empty.textContent = 'No discoverable groups match your search.';
    box.replaceChildren(empty);
    return;
  }
  box.replaceChildren();
  rows.forEach((g) => {
    const groupPath = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(String(g.id || ''))
      ? '/ui/groups/' + encodeURIComponent(String(g.id)) : null;
    if (!groupPath) return;
    const card = document.createElement('article');
    card.className = 'group-discover-card';
    const main = document.createElement('div');
    main.className = 'group-discover-main';
    const mark = document.createElement('div');
    mark.className = 'group-card-mark';
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('width', '19'); svg.setAttribute('height', '19');
    svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor'); svg.setAttribute('stroke-width', '1.8');
    svg.setAttribute('aria-hidden', 'true');
    const personPath = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    personPath.setAttribute('d', 'M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2');
    const personCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    personCircle.setAttribute('cx', '9'); personCircle.setAttribute('cy', '7');
    personCircle.setAttribute('r', '4');
    const secondPath = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    secondPath.setAttribute('d', 'M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75');
    svg.append(personPath, personCircle, secondPath);
    mark.append(svg);
    const copy = document.createElement('div');
    copy.className = 'group-card-copy';
    const title = document.createElement('h3');
    title.textContent = g.name;
    const meta = document.createElement('div');
    meta.className = 'group-card-meta';
    const visibility = document.createElement('span');
    visibility.className = 'badge ' + (g.is_public ? 'pub' : 'type');
    visibility.textContent = g.is_public ? 'Public' : 'Private';
    const members = document.createElement('span');
    members.textContent = g.member_count + (g.member_count === 1 ? ' member' : ' members');
    const materials = document.createElement('span');
    materials.textContent = g.subject_count + (g.subject_count === 1 ? ' material' : ' materials');
    meta.append(visibility, members, materials);
    copy.append(title, meta);
    main.append(mark, copy);
    const actions = document.createElement('div');
    actions.className = 'group-discover-actions';
    if (g.already_member) {
      const open = document.createElement('a');
      open.className = 'btn btn-outline btn-sm';
      open.href = groupPath;
      open.textContent = 'Open group';
      actions.append(open);
    } else if (g.is_public) {
      const join = document.createElement('button');
      join.className = 'btn btn-primary btn-sm';
      join.type = 'button';
      join.textContent = 'Join group';
      join.onclick = async () => {
        join.disabled = true;
        const res = await fetch('/api/groups/' + encodeURIComponent(String(g.id)) + '/join-public', { method: 'POST' });
        if (res.ok) window.location.assign(groupPath);
        else { join.disabled = false; showGroupActionError(await res.text()); }
      };
      actions.append(join);
    } else if (g.has_pending_request) {
      const pending = document.createElement('span');
      pending.className = 'badge group-pending-badge';
      pending.textContent = 'Request pending';
      actions.append(pending);
    } else {
      const request = document.createElement('button');
      request.className = 'btn btn-outline btn-sm';
      request.type = 'button';
      request.textContent = 'Request to join';
      request.onclick = async () => {
        request.disabled = true;
        const res = await fetch('/api/groups/' + g.id + '/join-requests', {
          method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({})
        });
        if (res.ok) runGroupSearch();
        else { request.disabled = false; showGroupActionError(await res.text()); }
      };
      actions.append(request);
    }
    card.append(main, actions);
    box.append(card);
  });
}
function showGroupActionError(message) {
  const box = document.getElementById('group-search-results');
  if (box) {
    const error = document.createElement('p');
    error.className = 'group-inline-error';
    error.textContent = message;
    box.prepend(error);
  }
}
let groupSearchTimer;
async function runGroupSearch() {
  const input = document.getElementById('group-search-input');
  const box = document.getElementById('group-search-results');
  if (!box) return;
  const loading = document.createElement('div');
  loading.className = 'group-discover-empty';
  loading.textContent = 'Searching…';
  box.replaceChildren(loading);
  const q = input?.value || '';
  const res = await fetch('/api/groups/search?q=' + encodeURIComponent(q));
  if (!res.ok) {
    const error = document.createElement('div');
    error.className = 'group-discover-empty';
    error.textContent = 'Could not load groups. Please try again.';
    box.replaceChildren(error);
    return;
  }
  renderDiscoverGroups(await res.json());
}
const groupSearchInput = document.getElementById('group-search-input');
groupSearchInput?.addEventListener('input', () => {
  window.clearTimeout(groupSearchTimer);
  groupSearchTimer = window.setTimeout(runGroupSearch, 220);
});
groupSearchInput?.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') { event.preventDefault(); window.clearTimeout(groupSearchTimer); runGroupSearch(); }
});
runGroupSearch();"""
    return _render_page(
        ctx,
        snap,
        title="Study Groups",
        active_nav="groups",
        body_html=body_html,
        extra_script=groups_js,
    )


@router.get("/ui/groups/{group_id}", response_class=HTMLResponse)
def group_detail_page(group_id: uuid.UUID, ctx: PortalUiDep) -> HTMLResponse:
    if ctx.user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Auth required.")
    snap = load_portal_snapshot(ctx)
    with ctx.container.session_provider() as session:
        group, member = ctx.container.group_service.get_group_and_member(
            session, group_id=group_id, user_id=ctx.user.id
        )
        if group is None or member is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not a member of this study group.",
            )
        invite = ctx.container.group_service.get_or_rotate_invite(
            session,
            group_id=group.id,
            actor_user_id=ctx.user.id,
            force_refresh=False,
            settings=ctx.container.settings,
        )
        is_leader = member.role == "owner"
        all_items = list(
            session.scalars(
                select(StudyGroupItem)
                .options(
                    selectinload(StudyGroupItem.subject),
                    selectinload(StudyGroupItem.document),
                    selectinload(StudyGroupItem.shared_by),
                )
                .where(StudyGroupItem.group_id == group.id)
                .order_by(StudyGroupItem.created_at.desc())
            ).all()
        )
        members = list(
            session.execute(
                select(StudyGroupMember, User)
                .join(User, StudyGroupMember.user_id == User.id)
                .where(StudyGroupMember.group_id == group.id)
                .order_by(StudyGroupMember.role, User.email)
            ).all()
        )
        pending_requests = (
            list(
                session.execute(
                    select(StudyGroupJoinRequest, User)
                    .join(User, StudyGroupJoinRequest.user_id == User.id)
                    .where(
                        StudyGroupJoinRequest.group_id == group.id,
                        StudyGroupJoinRequest.status == "pending",
                    )
                    .order_by(StudyGroupJoinRequest.created_at.desc())
                ).all()
            )
            if is_leader
            else []
        )

    visible_items = [
        item
        for item in all_items
        if item.is_approved or is_leader or item.shared_by_user_id == ctx.user.id
    ]
    by_subject: dict[tuple[str, str], list[StudyGroupItem]] = defaultdict(list)
    for item in visible_items:
        subject = item.subject
        subject_key = (
            str(subject.id) if subject else "unknown",
            f"{subject.code} — {subject.name}" if subject else "Other materials",
        )
        by_subject[subject_key].append(item)

    subject_sections: list[str] = []
    for (_subject_id, subject_label), subject_items in sorted(
        by_subject.items(), key=lambda entry: entry[0][1].casefold()
    ):
        rows: list[str] = []
        for item in subject_items:
            document = item.document
            filename = document.title if document else "Shared document"
            filename_ext = (document.source_filename.rsplit(".", 1)[-1] if document and "." in document.source_filename else "FILE").upper()
            sharer = (
                "You"
                if item.shared_by_user_id == ctx.user.id
                else (
                    item.shared_by.full_name.strip() or item.shared_by.email.split("@", 1)[0]
                    if item.shared_by
                    else "Group member"
                )
            )
            status_label = (
                f'<span class="badge pub">{icon_check(12)} Approved</span>'
                if item.is_approved
                else '<span class="badge draft">Pending approval</span>'
            )
            actions: list[str] = []
            if item.is_approved or is_leader or item.shared_by_user_id == ctx.user.id:
                actions.append(
                    f'<a class="btn btn-outline btn-sm" href="/ui/documents/{item.document_id}">Inspect</a>'
                )
            if is_leader and not item.is_approved:
                actions.append(
                    f'<button type="button" class="btn btn-primary btn-sm" '
                    f'onclick="approveGroupItem(\'{group.id}\', \'{item.id}\')">Approve</button>'
                )
            if is_leader or item.shared_by_user_id == ctx.user.id:
                actions.append(
                    f'<button type="button" class="btn btn-quiet-danger btn-sm" '
                    f'onclick="removeGroupItem(\'{group.id}\', \'{item.id}\')">Remove</button>'
                )
            rows.append(f"""
<article class="group-material-row">
  <div class="group-file-mark" aria-hidden="true">{icon_file(18)}<span>{esc(filename_ext[:4])}</span></div>
  <div class="group-material-copy"><h4>{esc(filename)}</h4><p>Shared by {esc(sharer)}</p></div>
  <div class="group-material-state">{status_label}</div>
  <div class="group-material-actions">{''.join(actions)}</div>
</article>""")
        subject_sections.append(f"""
<section class="group-subject-block" aria-label="{esc(subject_label)}">
  <div class="group-subject-heading"><h3>{esc(subject_label)}</h3><span>{len(rows)} {'file' if len(rows) == 1 else 'files'}</span></div>
  <div class="group-material-list">{''.join(rows)}</div>
</section>""")

    materials_html = "".join(subject_sections) or f"""
<div class="group-empty-state group-material-empty">
  <div class="group-empty-icon">{icon_file(22)}</div>
  <h3>No materials shared yet</h3>
  <p>Add selected documents from your Personal Library. Your other materials remain private.</p>
  <button type="button" class="btn btn-primary" onclick="openSharePersonalModal('{group.id}')">{icon_plus(14)} Add from Personal Library</button>
</div>"""

    member_preview = "".join(
        f"""
<div class="group-person-row">
  <span class="group-avatar" aria-hidden="true">{esc(_initials(user.full_name or user.email))}</span>
  <span class="group-person-name">{esc(user.full_name.strip() or user.email.split('@', 1)[0])}</span>
  <span class="group-person-role">{'Leader' if group_member.role == 'owner' else 'Member'}</span>
</div>"""
        for group_member, user in members[:4]
    )
    member_modal_rows_list: list[str] = []
    for group_member, user in members:
        remove_member_button = (
            f'<button type="button" class="btn btn-quiet-danger btn-sm" '
            f'onclick="removeMember(\'{group.id}\', \'{user.id}\')">Remove</button>'
            if is_leader and group_member.role != "owner"
            else ""
        )
        member_modal_rows_list.append(f"""
<div class="group-person-row group-member-modal-row">
  <span class="group-avatar" aria-hidden="true">{esc(_initials(user.full_name or user.email))}</span>
  <span class="group-person-name-wrap"><strong>{esc(user.full_name.strip() or user.email.split('@', 1)[0])}</strong><small>{esc(user.email)}</small></span>
  <span class="group-person-role">{'Leader' if group_member.role == 'owner' else 'Member'}</span>
  {remove_member_button}
</div>""")
    member_modal_rows = "".join(member_modal_rows_list)
    # Keep the member preview compact; the full list is available on demand.
    member_preview += (
        f'<button type="button" class="btn btn-outline btn-sm group-view-members" '
        f'onclick="openModal(\'group-members-modal\')">View all {len(members)} members</button>'
        if len(members) > 4
        else ""
    )

    base_url = ctx.container.settings.public_base_url.rstrip("/")
    join_url = f"{base_url}/join?code={invite.code}"
    exp_str = fmt_date(invite.expires_at)
    refresh_button = (
        '<button type="button" class="btn btn-outline btn-sm" id="btn-refresh-group-code">Refresh code</button>'
        if is_leader
        else ""
    )
    request_section = ""
    if pending_requests:
        request_rows = "".join(
            f"""
<div class="group-request-row">
  <span class="group-avatar" aria-hidden="true">{esc(_initials(user.full_name or user.email))}</span>
  <div class="group-request-copy"><strong>{esc(user.full_name.strip() or user.email.split('@', 1)[0])}</strong><small>{esc(r.message or 'Requested to join')}</small></div>
  <div class="group-request-actions">
    <button type="button" class="btn btn-primary btn-sm" onclick="reviewJoinReq('{group.id}', '{r.id}', true)">Approve</button>
    <button type="button" class="btn btn-outline btn-sm" onclick="reviewJoinReq('{group.id}', '{r.id}', false)">Decline</button>
  </div>
</div>"""
            for r, user in pending_requests
        )
        request_section = f"""
<section class="card group-side-card" aria-labelledby="group-requests-title">
  <div class="group-side-heading"><div><h2 id="group-requests-title">Join requests</h2><p>{len(pending_requests)} waiting for review</p></div><span class="group-request-count">{len(pending_requests)}</span></div>
  <div class="group-request-list">{request_rows}</div>
</section>"""

    settings_section = ""
    if is_leader:
        settings_section = f"""
<details class="card group-settings-card" id="group-settings">
  <summary><span class="group-settings-summary">Group settings</span><span class="group-settings-hint">Leader only</span></summary>
  <form id="group-settings-form" class="group-settings-form">
    <label class="form-label" for="group-name-input">Group name</label>
    <input id="group-name-input" class="form-input" name="name" value="{esc(group.name)}" maxlength="120" required />
    <label class="group-toggle"><input type="checkbox" name="is_discoverable" {'checked' if group.is_discoverable else ''} /><span><strong>Discoverable</strong><small>Show this group in search.</small></span></label>
    <label class="group-toggle"><input type="checkbox" name="is_public" {'checked' if group.is_public else ''} /><span><strong>Public group</strong><small>Anyone can join directly.</small></span></label>
    <label class="group-toggle"><input type="checkbox" name="require_publish_approval" {'checked' if group.require_publish_approval else ''} /><span><strong>Approve shared materials</strong><small>Review files before other members can open them.</small></span></label>
    <div class="group-settings-submit"><button type="submit" class="btn btn-primary btn-sm">Save settings</button><span id="group-settings-status" class="status-msg"></span></div>
  </form>
</details>"""

    shared_docs_state = {
        str(item.document_id): {"approved": bool(item.is_approved)} for item in all_items
    }
    detail_script = f"""
window.ACTIVE_GROUP_ID = {json_for_html_script(str(group.id))};
window.GROUP_REQUIRE_APPROVAL = {json_for_html_script(bool(group.require_publish_approval))};
window.GROUP_SHARED_DOCUMENTS = {json_for_html_script(shared_docs_state)};
function copyGroupCode() {{
  const code = document.getElementById('group-invite-code')?.textContent || '';
  navigator.clipboard?.writeText(code).then(() => {{
    const status = document.getElementById('group-invite-status');
    if (status) status.textContent = 'Invite code copied';
  }});
}}
function copyGroupUrl() {{
  const url = document.getElementById('group-join-url')?.textContent || '';
  navigator.clipboard?.writeText(url).then(() => {{
    const status = document.getElementById('group-invite-status');
    if (status) status.textContent = 'Invite link copied';
  }});
}}
document.getElementById('btn-refresh-group-code')?.addEventListener('click', async () => {{
  const status = document.getElementById('group-invite-status');
  const response = await fetch('/api/groups/{group.id}/invite/refresh', {{ method: 'POST' }});
  if (response.ok) location.reload();
  else if (status) {{ status.classList.add('err'); status.textContent = await response.text(); }}
}});
document.getElementById('group-settings-form')?.addEventListener('submit', async (event) => {{
  event.preventDefault();
  const form = event.currentTarget;
  const status = document.getElementById('group-settings-status');
  const data = new FormData(form);
  const response = await fetch('/api/groups/{group.id}', {{
    method: 'PATCH', headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{
      name: data.get('name'), is_discoverable: data.has('is_discoverable'),
      is_public: data.has('is_public'), require_publish_approval: data.has('require_publish_approval')
    }})
  }});
  if (response.ok) location.reload();
  else if (status) {{ status.classList.add('err'); status.textContent = await response.text(); }}
}});
async function approveGroupItem(groupId, itemId) {{
  const response = await fetch('/api/groups/' + groupId + '/items/' + itemId + '/approve', {{ method: 'POST' }});
  if (response.ok) location.reload(); else window.alert(await response.text());
}}
async function removeGroupItem(groupId, itemId) {{
  if (!window.confirm('Remove this material from the group? The original stays in its owner’s Personal Library.')) return;
  const response = await fetch('/api/groups/' + groupId + '/items/' + itemId, {{ method: 'DELETE' }});
  if (response.ok) location.reload(); else window.alert(await response.text());
}}
async function reviewJoinReq(groupId, requestId, approve) {{
  const response = await fetch('/api/groups/' + groupId + '/join-requests/' + requestId + '/review?approve=' + approve, {{ method: 'POST' }});
  if (response.ok) location.reload(); else window.alert(await response.text());
}}
async function removeMember(groupId, userId) {{
  if (!window.confirm('Remove this member from the study group?')) return;
  const response = await fetch('/api/groups/' + groupId + '/members/' + userId, {{ method: 'DELETE' }});
  if (response.ok) location.reload(); else window.alert(await response.text());
}}
"""

    body_html = f"""
<section class="groups-page group-detail-page" aria-labelledby="group-detail-title">
  <nav class="group-breadcrumb" aria-label="Breadcrumb"><a href="/ui/groups">Study Groups</a><span aria-hidden="true">/</span><span>{esc(group.name)}</span></nav>
  <header class="group-detail-header">
    <div class="group-detail-title-wrap">
      <div class="group-card-mark group-detail-mark" aria-hidden="true">{icon_users(21)}</div>
      <div>
        <h1 id="group-detail-title" class="hero-title">{esc(group.name)}</h1>
        <div class="group-detail-meta">
          <span class="badge {'pub' if group.is_public else 'type'}">{'Public' if group.is_public else 'Private'}</span>
          <span>{len(members)} {'member' if len(members) == 1 else 'members'}</span>
          <span>{len(visible_items)} shared {'material' if len(visible_items) == 1 else 'materials'}</span>
          <span>{'Group leader' if is_leader else 'Member'}</span>
        </div>
      </div>
    </div>
    <div class="group-detail-actions">
      <button type="button" class="btn btn-primary" onclick="openSharePersonalModal('{group.id}')">{icon_plus(15)} Add from Personal Library</button>
      <button type="button" class="btn btn-outline" onclick="copyGroupUrl()">{icon_link(15)} Invite members</button>
      {'<a class="btn btn-outline group-settings-menu" href="#group-settings">Settings</a>' if is_leader else ''}
    </div>
  </header>

  <div class="group-detail-layout">
    <section class="card group-materials-card" aria-labelledby="group-materials-title">
      <div class="group-panel-heading"><div><h2 id="group-materials-title">Shared materials</h2><p>Files are shared by reference; original documents remain in each member’s Personal Library.</p></div><span class="group-panel-count">{len(visible_items)}</span></div>
      <div class="group-material-content">{materials_html}</div>
    </section>

    <aside class="group-management-column" aria-label="Group management">
      <section class="card group-side-card group-invite-card" aria-labelledby="group-invite-title">
        <div class="group-side-heading"><div><h2 id="group-invite-title">Invite members</h2><p>Codes rotate every {ctx.container.settings.group_invite_ttl_hours} hours.</p></div><span class="group-invite-icon">{icon_link(17)}</span></div>
        <div class="group-code-box"><span>Invite code</span><code id="group-invite-code">{esc(invite.code)}</code><button type="button" class="btn btn-outline btn-sm" onclick="copyGroupCode()">Copy</button></div>
        <div class="group-invite-expiry">Expires {esc(exp_str)}</div>
        <div class="group-invite-buttons"><button type="button" class="btn btn-primary btn-sm" onclick="copyGroupUrl()">Copy invite link</button>{refresh_button}</div>
        <code class="group-hidden-url" id="group-join-url">{esc(join_url)}</code>
        <span id="group-invite-status" class="group-inline-status" aria-live="polite"></span>
      </section>

      <section class="card group-side-card" aria-labelledby="group-members-title">
        <div class="group-side-heading"><div><h2 id="group-members-title">Members</h2><p>{len(members)} in this group</p></div><button type="button" class="btn btn-outline btn-sm" onclick="openModal('group-members-modal')">View all</button></div>
        <div class="group-people-list">{member_preview}</div>
      </section>
      {request_section}
      {settings_section}
    </aside>
  </div>
</section>

<div class="modal-backdrop" id="group-members-modal" role="dialog" aria-modal="true" aria-labelledby="group-members-modal-title">
  <div class="modal-card group-members-dialog">
    <div class="modal-hdr"><div><h2 id="group-members-modal-title" class="modal-title">Group members</h2><p class="group-modal-subtitle">{len(members)} people in {esc(group.name)}</p></div><button type="button" class="icon-btn" aria-label="Close members" onclick="closeModal('group-members-modal')">&times;</button></div>
    <div class="group-member-modal-list">{member_modal_rows}</div>
  </div>
</div>"""

    return _render_page(
        ctx,
        snap,
        title=f"{group.name} — Study Group",
        active_nav=f"group-{group.id}",
        body_html=body_html,
        extra_script=detail_script,
    )
