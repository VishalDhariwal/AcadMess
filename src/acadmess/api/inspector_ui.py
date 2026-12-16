"""Server-rendered Unified Portal (Personal & University) and Slide Inspector."""

import html
import json
import uuid

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import PortalContext, PortalUiDep
from acadmess.db.models import (
    CourseUnit,
    Document,
    Page,
    SemesterCourse,
    Subject,
    SubjectInstructor,
    User,
    WorkspaceInviteCode,
    WorkspaceMembership,
)
from acadmess.services.workspaces import QuotaUsage

router = APIRouter(tags=["inspector-ui"])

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


def _render_connect_llm_panel(ctx: PortalContext) -> str:
    base_url = ctx.container.settings.public_base_url.rstrip("/")
    mcp_url = f"{base_url}/mcp/"
    ws_note = ""
    if ctx.active_workspace is not None:
        ws_note = (
            f"<p>Currently active workspace: <strong>{_esc(ctx.active_workspace.name)}</strong> "
            f"(<span class='badge'>{_esc(ctx.active_workspace.kind)} / {_esc(ctx.role)}</span>). "
            "When authenticating in ChatGPT or Claude, you can select one or multiple workspaces "
            "to share with your AI tutor.</p>"
        )
    join_card = ""
    if ctx.user is not None:
        join_card = """
  <div class="card" style="margin-top:16px;">
    <h3>Join a University Semester with Invite Code</h3>
    <p style="font-size:0.88rem;color:var(--muted);margin-top:0;">
      Have a semester invite code from your University Admin? Redeem it here to add that
      university workspace to your account.
    </p>
    <form id="join-invite-form" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
      <input name="code" placeholder="e.g. UNIA-S5-A1B2C3" style="max-width:280px;" required />
      <button type="submit" style="margin-top:0;">Join University Workspace</button>
      <span id="join-invite-status" class="status-msg"></span>
    </form>
  </div>"""
    return f"""
<div class="card">
  <h2>Connect Acadmess to ChatGPT or Claude</h2>
  <p style="color:var(--muted);margin-top:0;">
    Acadmess connects directly to external LLMs over <strong>MCP (OAuth 2.1 + PKCE)</strong>.
    Your LLM retrieves your indexed lecture slides, diagrams, tables, and personal notes on demand.
  </p>
  {ws_note}
  <label>Your Hosted MCP Server URL</label>
  <div class="mcp-url-box">
    <code id="mcp-endpoint-url">{_esc(mcp_url)}</code>
    <button type="button" class="sm" onclick="copyMcpUrl()">Copy URL</button>
    <span id="copy-mcp-msg" class="status-msg"></span>
  </div>
  <ol style="font-size:0.9rem;line-height:1.65;padding-left:20px;">
    <li>Open <strong>ChatGPT</strong> (Plugins / Connectors &rarr; Add custom MCP server)
      or <strong>Claude</strong>.</li>
    <li>Paste the <strong>Server URL</strong> above and choose
      <strong>OAuth</strong> authentication.</li>
    <li>Sign in with your Acadmess email/password and check the workspace(s)
      you want to expose.</li>
    <li>Ask questions like <em>&ldquo;Search my slides for U-Net skip connections&rdquo;</em>
      or <em>&ldquo;List my subjects&rdquo;</em>.</li>
  </ol>
</div>
{join_card}"""


def _render_uni_admin_panels(
    ctx: PortalContext,
    members: list[tuple[WorkspaceMembership, User]],
    instructors: list[tuple[SubjectInstructor, Subject, User]],
    invites: list[WorkspaceInviteCode],
    subj_options: str,
) -> tuple[str, str]:
    ws_id = ctx.active_workspace_id
    if ws_id is None:
        return "", ""

    member_rows = "".join(
        f"<tr>"
        f"<td>{_esc(u.full_name)}</td>"
        f"<td>{_esc(u.email)}</td>"
        f"<td><span class='badge ver'>{_esc(m.role)}</span></td>"
        f"<td>{_esc(m.program or '—')}</td>"
        f"<td>{f'Sem {m.current_semester}' if m.current_semester else '—'}</td>"
        f"<td><span class='badge'>{_esc(m.status)}</span></td>"
        f"</tr>"
        for m, u in members
    ) or "<tr><td colspan='6'>No members yet.</td></tr>"

    inst_rows = "".join(
        f"<tr>"
        f"<td><strong>{_esc(s.code)}</strong> — {_esc(s.name)}</td>"
        f"<td>{_esc(u.full_name)} ({_esc(u.email)})</td>"
        f"<td><button type='button' class='sm danger' "
        f"onclick=\"unassignInstructor('{ws_id}', '{s.id}', '{u.id}')\">Remove</button></td>"
        f"</tr>"
        for _si, s, u in instructors
    ) or "<tr><td colspan='3'>No subject instructors assigned yet.</td></tr>"

    invite_rows = "".join(
        f"<tr>"
        f"<td><code>{_esc(inv.code)}</code></td>"
        f"<td>{_esc(inv.program)}</td>"
        f"<td>Sem {inv.semester}</td>"
        f"<td>{inv.used_count} / {_esc(inv.max_uses if inv.max_uses is not None else '∞')}</td>"
        f"<td><span class='badge {'pub' if inv.is_active else 'draft'}'>"
        f"{'Active' if inv.is_active else 'Revoked'}</span></td>"
        f"<td>"
        + (
            f"<button type='button' class='sm danger' "
            f"onclick=\"revokeInvite('{ws_id}', '{inv.id}')\">Revoke</button>"
            if inv.is_active
            else "—"
        )
        + "</td></tr>"
        for inv in invites
    ) or "<tr><td colspan='6'>No invite codes generated yet.</td></tr>"

    members_panel = f"""
<section id="tab-members" class="tab-panel">
  <div class="grid-2">
    <div class="card">
      <h2>Add / Approve Teacher or Student</h2>
      <form id="member-form">
        <label>Email</label>
        <input type="email" name="email" placeholder="prof@uni.edu" required />
        <label>Full Name</label>
        <input name="full_name" placeholder="Dr. Maya Rao" />
        <label>Password (required for new accounts, min 8 chars)</label>
        <input type="password" name="password" minlength="8"
          placeholder="Leave blank if user exists" />
        <label>Role</label>
        <select name="role">
          <option value="teacher">Teacher (Approved Faculty)</option>
          <option value="student">Student</option>
          <option value="admin">University Admin</option>
        </select>
        <label>Program (optional / for students)</label>
        <input name="program" placeholder="BTech CSE" />
        <label>Semester (1-8, optional)</label>
        <input type="number" name="current_semester" min="1" max="8" />
        <button type="submit">Add / Update Member</button>
        <span id="member-status" class="status-msg"></span>
      </form>
    </div>
    <div class="card">
      <h2>Assign Teacher to Subject</h2>
      <form id="instructor-form">
        <label>Subject</label>
        <select name="subject_code" required>{subj_options}</select>
        <label>Approved Teacher Email</label>
        <input type="email" name="email" placeholder="prof@uni.edu" required />
        <button type="submit">Assign Instructor</button>
        <span id="instructor-status" class="status-msg"></span>
      </form>
      <h3 style="margin-top:18px;">Subject Instructors</h3>
      <table class="doc-list">
        <thead><tr><th>Subject</th><th>Instructor</th><th>Action</th></tr></thead>
        <tbody>{inst_rows}</tbody>
      </table>
    </div>
  </div>
  <div class="card">
    <h2>Workspace Members</h2>
    <table class="doc-list">
      <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Program</th><th>Semester</th><th>Status</th></tr></thead>
      <tbody>{member_rows}</tbody>
    </table>
  </div>
</section>"""

    invites_panel = f"""
<section id="tab-invites" class="tab-panel">
  <div class="card">
    <h2>Generate Student Invite Code</h2>
    <p style="font-size:0.88rem;color:var(--muted);margin-top:0;">
      Share this code with students so they can join your University Workspace directly during
      <code>/signup</code> or from their portal header.
    </p>
    <form id="invite-form" class="grid-2">
      <div>
        <label>Program / Degree</label>
        <input name="program" placeholder="BTech CSE" required />
        <label>Semester (1-8)</label>
        <input type="number" name="semester" min="1" max="8" value="5" required />
      </div>
      <div>
        <label>Custom Code (optional)</label>
        <input name="code" placeholder="Auto-generated if blank" />
        <label>Max Uses (optional)</label>
        <input type="number" name="max_uses" min="1" placeholder="Unlimited if blank" />
        <button type="submit">Create Invite Code</button>
        <span id="invite-status" class="status-msg"></span>
      </div>
    </form>
  </div>
  <div class="card">
    <h2>Active &amp; Past Invite Codes</h2>
    <table class="doc-list">
      <thead><tr><th>Code</th><th>Program</th><th>Semester</th><th>Uses</th><th>Status</th><th>Action</th></tr></thead>
      <tbody>{invite_rows}</tbody>
    </table>
  </div>
</section>"""
    return members_panel, invites_panel


@router.get("/", response_class=HTMLResponse)
def library_dashboard(ctx: PortalUiDep) -> HTMLResponse:
    container = ctx.container
    active_ws = ctx.active_workspace
    is_personal = active_ws is not None and active_ws.kind == "personal"
    is_uni_admin = (active_ws is None) or (
        active_ws.kind == "university" and ctx.role == "admin"
    )
    is_teacher = (
        active_ws is not None and active_ws.kind == "university" and ctx.role == "teacher"
    )
    is_student = (
        active_ws is not None and active_ws.kind == "university" and ctx.role == "student"
    )
    show_uni_admin_tools = (
        active_ws is not None and active_ws.kind == "university" and ctx.role == "admin"
    )

    quota: QuotaUsage | None = None
    members: list[tuple[WorkspaceMembership, User]] = []
    instructors: list[tuple[SubjectInstructor, Subject, User]] = []
    invites: list[WorkspaceInviteCode] = []

    with container.session_provider() as session:
        subjects = container.course_service.list_subjects(
            session, workspace_id=ctx.active_workspace_id
        )
        if ctx.allowed_subject_ids is not None:
            subjects = [s for s in subjects if s.id in ctx.allowed_subject_ids]

        subj_ids = {s.id for s in subjects}

        unit_stmt = select(CourseUnit).order_by(CourseUnit.subject_id, CourseUnit.unit_order)
        if active_ws is not None:
            if not subj_ids:
                units = []
            else:
                units = list(
                    session.scalars(
                        unit_stmt.where(CourseUnit.subject_id.in_(subj_ids))
                    ).all()
                )
        else:
            units = list(session.scalars(unit_stmt).all())

        if is_personal:
            offerings = []
        else:
            off_stmt = (
                select(SemesterCourse)
                .options(selectinload(SemesterCourse.subject))
                .order_by(
                    SemesterCourse.university,
                    SemesterCourse.program,
                    SemesterCourse.semester,
                )
            )
            if active_ws is not None:
                off_stmt = off_stmt.where(SemesterCourse.workspace_id == active_ws.id)
            offerings = list(session.scalars(off_stmt).all())
            if ctx.allowed_subject_ids is not None:
                offerings = [o for o in offerings if o.subject_id in ctx.allowed_subject_ids]

        doc_stmt = (
            select(Document)
            .options(selectinload(Document.subject), selectinload(Document.unit))
            .order_by(Document.created_at.desc(), Document.version_number.desc())
        )
        if active_ws is not None:
            if not subj_ids:
                docs = []
            else:
                doc_stmt = doc_stmt.where(
                    Document.workspace_id == active_ws.id,
                    Document.subject_id.in_(subj_ids),
                )
                if not ctx.include_unpublished:
                    doc_stmt = doc_stmt.where(Document.is_published.is_(True))
                docs = list(session.scalars(doc_stmt).all())
        else:
            docs = list(session.scalars(doc_stmt).all())

        if active_ws is not None:
            quota = container.workspace_service.get_quota_usage(session, active_ws.id)
        if show_uni_admin_tools and active_ws is not None:
            members = list(
                session.execute(
                    select(WorkspaceMembership, User)
                    .join(User, WorkspaceMembership.user_id == User.id)
                    .where(WorkspaceMembership.workspace_id == active_ws.id)
                    .order_by(WorkspaceMembership.role, User.email)
                ).all()
            )
            instructors = list(
                session.execute(
                    select(SubjectInstructor, Subject, User)
                    .join(Subject, SubjectInstructor.subject_id == Subject.id)
                    .join(User, SubjectInstructor.user_id == User.id)
                    .where(Subject.workspace_id == active_ws.id)
                    .order_by(Subject.code, User.email)
                ).all()
            )
            invites = list(
                session.scalars(
                    select(WorkspaceInviteCode)
                    .where(WorkspaceInviteCode.workspace_id == active_ws.id)
                    .order_by(WorkspaceInviteCode.created_at.desc())
                ).all()
            )

        units_by_subj: dict[uuid.UUID, list[CourseUnit]] = {}
        for u in units:
            units_by_subj.setdefault(u.subject_id, []).append(u)

        docs_by_subj: dict[uuid.UUID, list[Document]] = {}
        for d in docs:
            docs_by_subj.setdefault(d.subject_id, []).append(d)

        offerings_by_subj: dict[uuid.UUID, list[SemesterCourse]] = {}
        for o in offerings:
            offerings_by_subj.setdefault(o.subject_id, []).append(o)

        universities = sorted({s.university or "Default" for s in subjects})
        programs = sorted({o.program for o in offerings})

        published_count = sum(1 for d in docs if _is_pub(d))
        draft_count = len(docs) - published_count

        uni_options = "".join(f'<option value="{_esc(u)}">{_esc(u)}</option>' for u in universities)
        prog_options = "".join(f'<option value="{_esc(p)}">{_esc(p)}</option>' for p in programs)
        sem_options = "".join(f'<option value="{i}">Sem {i}</option>' for i in range(1, 9))
        subj_options = "".join(
            f'<option value="{_esc(s.code)}" data-uni="{_esc(s.university)}" '
            f'data-sid="{s.id}">[{_esc(s.university)}] {_esc(s.code)} — {_esc(s.name)}</option>'
            for s in subjects
        )

        subject_rows = ""
        for s in subjects:
            s_units = units_by_subj.get(s.id, [])
            s_docs = docs_by_subj.get(s.id, [])
            s_offs = offerings_by_subj.get(s.id, [])
            sems_csv = ",".join(str(o.semester) for o in s_offs)
            progs_csv = "|".join(o.program for o in s_offs)
            sem_badges = "".join(
                f"<span class='badge {'ver' if o.is_elective else ''}'>"
                f"{_esc(o.program)} Sem {o.semester} "
                f"{'Elective' if o.is_elective else 'Core'}</span>"
                for o in s_offs
            ) or "<span style='color:var(--muted);font-size:0.82rem;'>—</span>"
            search_blob = (
                f"{s.university} {s.code} {s.name} {s.term or ''} {progs_csv}"
            ).lower()
            action_cell = (
                "<span class='badge'>Enrolled</span>"
                if is_student
                else (
                    f'<div class="actions">'
                    f'<button type="button" class="sm ghost" '
                    f'onclick="quickPickSubject(\'materials\', \'{_esc(s.code)}\', '
                    f'\'{_esc(s.university)}\')">Upload</button>'
                    f'<button type="button" class="sm ghost" '
                    f'onclick="quickAddUnit(\'{_esc(s.code)}\', '
                    f'\'{_esc(s.university)}\')">+ Unit</button>'
                    + (
                        f'<button type="button" class="sm ghost" '
                        f'onclick="quickPickSubject(\'curriculum\', \'{_esc(s.code)}\', '
                        f'\'{_esc(s.university)}\')">Assign Sem</button>'
                        if is_uni_admin
                        else ""
                    )
                    + "</div>"
                )
            )
            subject_rows += f"""
<tr class="filter-row" data-uni="{_esc(s.university)}" data-progs="{_esc(progs_csv)}"
    data-sems="{_esc(sems_csv)}" data-search="{_esc(search_blob)}">
  <td><span class="badge">{_esc(s.university)}</span></td>
  <td><strong>{_esc(s.code)}</strong></td>
  <td>{_esc(s.name)}</td>
  <td>{_esc(s.term or '—')}</td>
  <td>{sem_badges}</td>
  <td>{len(s_units)}</td>
  <td>{len(s_docs)}</td>
  <td>{action_cell}</td>
</tr>"""
        if not subject_rows:
            subject_rows = "<tr><td colspan='8'>No subjects registered yet.</td></tr>"

        offering_rows = ""
        for o in offerings:
            next_elec = "false" if o.is_elective else "true"
            toggle_lbl = "Make Core" if o.is_elective else "Make Elective"
            kind_badge = (
                f"<span class='badge ver'>Elective"
                f"{f' ({_esc(o.elective_group)})' if o.elective_group else ''}</span>"
                if o.is_elective
                else "<span class='badge'>Core</span>"
            )
            search_blob = (
                f"{o.university} {o.program} sem {o.semester} "
                f"{o.subject.code} {o.subject.name} {o.elective_group or ''}"
            ).lower()
            action_btns = (
                f"<div class='actions'>"
                f"<button type='button' class='sm ghost' "
                f"onclick=\"toggleOfferingElective('{o.id}', {next_elec})\">{toggle_lbl}</button>"
                f"<button type='button' class='sm danger' "
                f"onclick=\"removeOffering('{o.id}', '{_esc(o.subject.code)}', "
                f"{o.semester})\">Remove</button>"
                f"</div>"
                if is_uni_admin
                else "<span class='badge'>Read-only</span>"
            )
            offering_rows += f"""
<tr class="filter-row" data-uni="{_esc(o.university)}" data-progs="{_esc(o.program)}"
    data-sems="{o.semester}" data-search="{_esc(search_blob)}">
  <td><span class="badge">{_esc(o.university)}</span></td>
  <td>{_esc(o.program)}</td>
  <td><strong>Sem {o.semester}</strong></td>
  <td><strong>{_esc(o.subject.code)}</strong> — {_esc(o.subject.name)}</td>
  <td>{kind_badge}</td>
  <td>{action_btns}</td>
</tr>"""
        if not offering_rows:
            offering_rows = "<tr><td colspan='6'>No semester offerings assigned yet.</td></tr>"

        doc_rows = ""
        doc_version_options: list[dict[str, str]] = []
        for doc in docs:
            unit_label = f"Unit {doc.unit.unit_order}: {doc.unit.title}" if doc.unit else "—"
            pub = _is_pub(doc)
            ver = _ver_num(doc)
            pub_badge = (
                "<span class='badge pub'>Published</span>"
                if pub
                else "<span class='badge draft'>Draft</span>"
            )
            next_pub = "false" if pub else "true"
            pub_btn_lbl = "Unpublish" if pub else "Publish"
            s_offs = offerings_by_subj.get(doc.subject_id, [])
            sems_csv = ",".join(str(o.semester) for o in s_offs)
            progs_csv = "|".join(o.program for o in s_offs)
            search_blob = (
                f"{doc.subject.university} {doc.subject.code} {doc.subject.name} "
                f"{doc.title} {doc.source_filename} {unit_label}"
            ).lower()
            doc_version_options.append(
                {
                    "id": str(doc.id),
                    "subject_code": doc.subject.code,
                    "university": doc.subject.university,
                    "label": f"[{doc.subject.code}] {doc.title} (v{ver} - "
                    f"{'Published' if pub else 'Draft'})",
                }
            )
            title_cell = (
                f"<strong>{_esc(doc.title)}</strong> <span class='badge ver'>v{ver}</span>"
                if is_student
                else (
                    f"<a href='/ui/documents/{doc.id}'><strong>{_esc(doc.title)}</strong></a> "
                    f"<span class='badge ver'>v{ver}</span>"
                )
            )
            doc_actions = (
                "<span class='badge pub'>Authorized for MCP</span>"
                if is_student
                else (
                    f"<div class='actions'>"
                    f"<button type='button' class='sm {'ghost' if pub else ''}' "
                    f"onclick=\"toggleDocPublish('{doc.id}', {next_pub})\">{pub_btn_lbl}</button>"
                    f"<button type='button' class='sm ghost' "
                    f"onclick=\"startNewVersion('{doc.id}', '{_esc(doc.subject.code)}', "
                    f"'{_esc(doc.subject.university)}')\">+ Version</button>"
                    f"<a class='btn sm ghost' href='/ui/documents/{doc.id}'>Inspect</a>"
                    f"<button type='button' class='sm danger' "
                    f"onclick=\"deleteDoc('{doc.id}', '{_esc(doc.title)}')\">Delete</button>"
                    f"</div>"
                )
            )
            doc_rows += f"""
<tr class="filter-row" data-uni="{_esc(doc.subject.university)}"
    data-progs="{_esc(progs_csv)}" data-sems="{_esc(sems_csv)}"
    data-status="{'published' if pub else 'draft'}" data-search="{_esc(search_blob)}">
  <td><strong>[{_esc(doc.subject.university)}] {_esc(doc.subject.code)}</strong></td>
  <td>{title_cell}</td>
  <td>{_esc(unit_label)}</td>
  <td>{_esc(doc.doc_type)}</td>
  <td>{doc.total_pages}</td>
  <td><span class="badge">{_esc(doc.ingestion_status)}</span>{pub_badge}</td>
  <td>{doc_actions}</td>
</tr>"""
        if not doc_rows:
            doc_rows = "<tr><td colspan='7'>No documents available yet.</td></tr>"

    docs_json = json.dumps(doc_version_options)
    units_json = json.dumps(
        {
            f"{s.university}::{s.code}": [
                {"unit_order": u.unit_order, "title": u.title}
                for u in units_by_subj.get(s.id, [])
            ]
            for s in subjects
        }
    )

    ws_id_str = str(active_ws.id) if active_ws is not None else ""
    default_uni = active_ws.name if active_ws is not None else "Default"
    uni_readonly = "readonly" if active_ws is not None else ""

    role_banner = ""
    if is_teacher and active_ws is not None:
        role_banner = (
            f'<div class="hint-box" style="margin-bottom:14px;">'
            f'<strong>Teacher Workspace View</strong> — Showing your assigned subjects in '
            f'<strong>{_esc(active_ws.name)}</strong>. You can upload drafts, inspect slides, '
            f'and publish directly for your courses.'
            f"</div>"
        )
    elif is_student and ctx.active_membership is not None:
        role_banner = (
            f'<div class="hint-box" style="margin-bottom:14px;">'
            f'<strong>Student View</strong> &middot; Program: '
            f'<strong>{_esc(ctx.active_membership.program or "—")}</strong> &middot; '
            f'Semester: <strong>Sem '
            f'{_esc(ctx.active_membership.current_semester or "—")}</strong>. '
            f"Showing only published materials authorized for your current semester."
            f"</div>"
        )

    kpi_fourth = (
        f'<div class="kpi"><div class="val">{quota.used_mb} / {quota.max_mb} MB</div>'
        f'<div class="lbl">Storage Quota</div></div>'
        if quota is not None
        else f'<div class="kpi"><div class="val">{draft_count}</div>'
        f'<div class="lbl">Draft / Staged Versions</div></div>'
    )

    tabs_html = [
        f'<button type="button" class="tab-btn active" data-tab="courses">'
        f'Courses &amp; Units ({len(subjects)})</button>',
    ]
    if is_uni_admin:
        tabs_html.append(
            f'<button type="button" class="tab-btn" data-tab="curriculum">'
            f'Curriculum &amp; Electives ({len(offerings)})</button>'
        )
    tabs_html.append(
        f'<button type="button" class="tab-btn" data-tab="materials">'
        f'Materials &amp; Versions ({len(docs)})</button>'
    )
    if show_uni_admin_tools:
        tabs_html.append(
            f'<button type="button" class="tab-btn" data-tab="members">'
            f'Members &amp; Teachers ({len(members)})</button>'
        )
        tabs_html.append(
            f'<button type="button" class="tab-btn" data-tab="invites">'
            f'Student Invite Codes ({len(invites)})</button>'
        )
    tabs_html.append(
        '<button type="button" class="tab-btn" data-tab="connect">'
        'Connect to ChatGPT / Claude</button>'
    )

    course_forms_html = ""
    if not is_student:
        course_forms_html = f"""
  <div class="grid-2">
    <div class="card">
      <details id="subject-details">
        <summary>+ Add New Subject</summary>
        <form id="subject-form" style="margin-top:10px;">
          <label>Workspace / University</label>
          <input name="university" value="{_esc(default_uni)}" {uni_readonly} required />
          <label>Subject Code</label>
          <input name="code" placeholder="CSET245" required />
          <label>Course Name</label>
          <input name="name" placeholder="Image Segmentation" required />
          <label>Term (optional)</label>
          <input name="term" placeholder="Fall 2026" />
          <button type="submit">Add Subject</button>
          <span id="subject-status" class="status-msg"></span>
        </form>
      </details>
    </div>
    <div class="card">
      <details id="unit-details">
        <summary>+ Add Course Unit</summary>
        <form id="unit-form" style="margin-top:10px;">
          <label>Subject</label>
          <select name="subject_code" id="unit-subject-select" required>{subj_options}</select>
          <label>Unit Number</label>
          <input type="number" name="unit_order" value="1" min="1" required />
          <label>Unit Title</label>
          <input name="title" placeholder="Introduction &amp; Foundations" required />
          <button type="submit">Create Unit</button>
          <span id="unit-status" class="status-msg"></span>
        </form>
      </details>
    </div>
  </div>"""

    curriculum_panel = ""
    if is_uni_admin:
        curriculum_panel = f"""
<section id="tab-curriculum" class="tab-panel">
  <div class="card">
    <h2>Assign Subject to Semester</h2>
    <form id="curriculum-form" class="grid-2">
      <div>
        <label>University (auto-synced from Subject)</label>
        <input name="university" value="{_esc(default_uni)}" {uni_readonly} required />
        <label>Program / Degree</label>
        <input name="program" placeholder="BTech CSE" required />
        <label>Semester (1-8)</label>
        <input type="number" name="semester" min="1" max="8" value="5" required />
      </div>
      <div>
        <label>Subject</label>
        <select name="subject_code" id="curriculum-subject-select" required>{subj_options}</select>
        <label>Elective Group (optional)</label>
        <input name="elective_group" placeholder="AI Track" />
        <label style="display:flex;align-items:center;margin-top:10px;">
          <input type="checkbox" name="is_elective" value="true" />
          Mark as Elective Course
        </label>
        <button type="submit">Assign to Semester</button>
        <span id="curriculum-status" class="status-msg"></span>
      </div>
    </form>
  </div>

  <div class="card">
    <h2>Semester Curriculum &amp; Electives</h2>
    <table class="doc-list">
      <thead>
        <tr><th>University</th><th>Program</th><th>Semester</th><th>Subject</th><th>Type</th><th>Actions</th></tr>
      </thead>
      <tbody>{offering_rows}</tbody>
    </table>
  </div>
</section>"""

    upload_card_html = ""
    if not is_student:
        upload_card_html = f"""
  <div class="card">
    <h2>Upload Course Material or New Version (.pdf, .pptx, .docx)</h2>
    <form id="upload-form" class="grid-2">
      <div>
        <label>Subject</label>
        <select name="subject_code" id="upload-subject-select" required>{subj_options}</select>
        <label>Unit (optional)</label>
        <select name="unit_order" id="upload-unit-select">
          <option value="">(No Unit)</option>
        </select>
        <label>Upload as New Version of Existing Doc (optional)</label>
        <select name="parent_document_id" id="upload-parent-select">
          <option value="">New standalone document (v1)</option>
        </select>
        <div id="version-hint" class="hint-box" style="display:none;">
          New versions are processed as <strong>Draft</strong> so students continue receiving the
          current published version until you inspect the slides and publish.
        </div>
      </div>
      <div>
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
        <label style="display:flex;align-items:center;margin-top:10px;">
          <input type="checkbox" id="upload-publish-chk" name="is_published" value="true" checked />
          Publish immediately
        </label>
        <button type="submit">Upload &amp; Ingest</button>
        <span id="upload-status" class="status-msg"></span>
      </div>
    </form>
  </div>"""

    members_panel, invites_panel = (
        _render_uni_admin_panels(ctx, members, instructors, invites, subj_options)
        if show_uni_admin_tools
        else ("", "")
    )
    connect_panel = _render_connect_llm_panel(ctx)

    body = f"""
{role_banner}
<div class="kpi-grid">
  <div class="kpi"><div class="val">{len(subjects)}</div><div class="lbl">Subjects</div></div>
  <div class="kpi"><div class="val">{len(offerings) if not is_personal else len(units)}</div>
    <div class="lbl">{'Course Units' if is_personal else 'Semester Offerings'}</div></div>
  <div class="kpi"><div class="val">{published_count}</div>
    <div class="lbl">Published Docs</div></div>
  {kpi_fourth}
</div>

<div class="card">
  <div class="filter-bar">
    <div>
      <label for="filter-q">Search Courses, Offerings, or Materials</label>
      <input id="filter-q" type="search" placeholder="Filter by code, name, program, title..." />
    </div>
    <div>
      <label for="filter-uni">Workspace / Uni</label>
      <select id="filter-uni"><option value="">All</option>{uni_options}</select>
    </div>
    <div>
      <label for="filter-prog">Program</label>
      <select id="filter-prog"><option value="">All Programs</option>{prog_options}</select>
    </div>
    <div>
      <label for="filter-sem">Semester</label>
      <select id="filter-sem"><option value="">All Semesters</option>{sem_options}</select>
    </div>
    <div>
      <label for="filter-status">Doc Status</label>
      <select id="filter-status">
        <option value="">All Statuses</option>
        <option value="published">Published</option>
        <option value="draft">Draft</option>
      </select>
    </div>
    <div>
      <button type="button" class="ghost" id="clear-filters" style="margin-top:0;">Reset</button>
    </div>
  </div>
</div>

<div class="tabs">{''.join(tabs_html)}</div>

<section id="tab-courses" class="tab-panel active">
  {course_forms_html}
  <div class="card">
    <h2>Registered Subjects</h2>
    <table class="doc-list">
      <thead>
        <tr>
          <th>Workspace</th><th>Code</th><th>Course Name</th><th>Term</th>
          <th>Assigned Semesters</th><th>Units</th><th>Docs</th><th>Actions</th>
        </tr>
      </thead>
      <tbody>{subject_rows}</tbody>
    </table>
  </div>
</section>

{curriculum_panel}

<section id="tab-materials" class="tab-panel">
  {upload_card_html}
  <div class="card">
    <h2>Ingested Documents &amp; Version Status</h2>
    <table class="doc-list">
      <thead>
        <tr>
          <th>Course</th><th>Title &amp; Version</th><th>Unit</th>
          <th>Type</th><th>Pages</th><th>Status</th><th>Actions</th>
        </tr>
      </thead>
      <tbody>{doc_rows}</tbody>
    </table>
  </div>
</section>

{members_panel}
{invites_panel}

<section id="tab-connect" class="tab-panel">
  {connect_panel}
</section>

<script>
const UNITS_BY_SUBJ = {units_json};
const DOC_VERSIONS = {docs_json};
const ACTIVE_WS_ID = {json.dumps(ws_id_str)};

function switchTab(tabName) {{
  document.querySelectorAll('.tab-btn').forEach(
    b => b.classList.toggle('active', b.dataset.tab === tabName)
  );
  document.querySelectorAll('.tab-panel').forEach(
    p => p.classList.toggle('active', p.id === 'tab-' + tabName)
  );
  sessionStorage.setItem('acadmess_active_tab', tabName);
}}
document.querySelectorAll('.tab-btn').forEach(btn => {{
  btn.addEventListener('click', () => switchTab(btn.dataset.tab));
}});
const savedTab = sessionStorage.getItem('acadmess_active_tab');
if (savedTab && document.getElementById('tab-' + savedTab)) {{ switchTab(savedTab); }}

function applyFilters() {{
  const q = document.getElementById('filter-q').value.trim().toLowerCase();
  const uni = document.getElementById('filter-uni').value;
  const prog = document.getElementById('filter-prog').value;
  const sem = document.getElementById('filter-sem').value;
  const st = document.getElementById('filter-status').value;

  document.querySelectorAll('tr.filter-row').forEach(tr => {{
    const matchQ = !q || (tr.dataset.search || '').includes(q);
    const matchUni = !uni || tr.dataset.uni === uni;
    const progs = (tr.dataset.progs || '').split('|').filter(Boolean);
    const sems = (tr.dataset.sems || '').split(',').filter(Boolean);
    const matchProg = !prog || progs.includes(prog);
    const matchSem = !sem || sems.includes(sem);
    const rowSt = tr.dataset.status || '';
    const matchSt = !st || !rowSt || rowSt === st;
    tr.style.display = (matchQ && matchUni && matchProg && matchSem && matchSt) ? '' : 'none';
  }});
}}
['filter-q', 'filter-uni', 'filter-prog', 'filter-sem', 'filter-status'].forEach(id => {{
  const el = document.getElementById(id);
  if (el) {{
    el.addEventListener('input', applyFilters);
    el.addEventListener('change', applyFilters);
  }}
}});
const clearBtn = document.getElementById('clear-filters');
if (clearBtn) {{
  clearBtn.addEventListener('click', () => {{
    ['filter-q', 'filter-uni', 'filter-prog', 'filter-sem', 'filter-status'].forEach(id => {{
      const el = document.getElementById(id);
      if (el) el.value = '';
    }});
    applyFilters();
  }});
}}

function selectSubjectOption(selId, code, uni) {{
  const sel = document.getElementById(selId);
  if (!sel) return;
  for (const opt of sel.options) {{
    if (opt.value === code && (!uni || opt.dataset.uni === uni)) {{
      opt.selected = true;
      break;
    }}
  }}
  sel.dispatchEvent(new Event('change'));
}}

function quickPickSubject(tab, code, uni) {{
  switchTab(tab);
  if (tab === 'materials') {{
    selectSubjectOption('upload-subject-select', code, uni);
  }} else if (tab === 'curriculum') {{
    selectSubjectOption('curriculum-subject-select', code, uni);
    const inp = document.querySelector('#curriculum-form input[name="university"]');
    if (inp) inp.value = uni;
  }}
}}

function quickAddUnit(code, uni) {{
  switchTab('courses');
  const det = document.getElementById('unit-details');
  if (det) det.open = true;
  selectSubjectOption('unit-subject-select', code, uni);
}}

function syncUploadPickers() {{
  const sel = document.getElementById('upload-subject-select');
  if (!sel) return;
  const opt = sel.selectedOptions[0];
  if (!opt) return;
  const key = opt.dataset.uni + '::' + opt.value;
  const unitSel = document.getElementById('upload-unit-select');
  if (unitSel) {{
    unitSel.innerHTML = '<option value="">(No Unit)</option>';
    (UNITS_BY_SUBJ[key] || []).forEach(u => {{
      const o = document.createElement('option');
      o.value = String(u.unit_order);
      o.textContent = 'Unit ' + u.unit_order + ': ' + u.title;
      unitSel.appendChild(o);
    }});
  }}
  const parentSel = document.getElementById('upload-parent-select');
  if (parentSel) {{
    parentSel.innerHTML = '<option value="">New standalone document (v1)</option>';
    DOC_VERSIONS.filter(
      d => d.subject_code === opt.value && d.university === opt.dataset.uni
    ).forEach(d => {{
      const o = document.createElement('option');
      o.value = d.id;
      o.textContent = d.label;
      parentSel.appendChild(o);
    }});
  }}
  syncVersionCheckbox();
}}
function syncVersionCheckbox() {{
  const p = document.getElementById('upload-parent-select');
  const chk = document.getElementById('upload-publish-chk');
  const hint = document.getElementById('version-hint');
  if (!p || !chk || !hint) return;
  if (p.value) {{
    chk.checked = false;
    chk.disabled = true;
    hint.style.display = 'block';
  }} else {{
    chk.disabled = false;
    hint.style.display = 'none';
  }}
}}
const upSubjSel = document.getElementById('upload-subject-select');
if (upSubjSel) upSubjSel.addEventListener('change', syncUploadPickers);
const upParentSel = document.getElementById('upload-parent-select');
if (upParentSel) upParentSel.addEventListener('change', syncVersionCheckbox);
syncUploadPickers();

const currSubjSel = document.getElementById('curriculum-subject-select');
if (currSubjSel) {{
  currSubjSel.addEventListener('change', (e) => {{
    const opt = e.target.selectedOptions[0];
    const inp = document.querySelector('#curriculum-form input[name="university"]');
    if (opt && opt.dataset.uni && inp) inp.value = opt.dataset.uni;
  }});
}}

function startNewVersion(docId, code, uni) {{
  switchTab('materials');
  selectSubjectOption('upload-subject-select', code, uni);
  const p = document.getElementById('upload-parent-select');
  if (p) p.value = docId;
  syncVersionCheckbox();
  window.scrollTo({{ top: 0, behavior: 'smooth' }});
}}

const subjForm = document.getElementById('subject-form');
if (subjForm) {{
  subjForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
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
    else {{ document.getElementById('subject-status').textContent = await res.text(); }}
  }});
}}

const unitForm = document.getElementById('unit-form');
if (unitForm) {{
  unitForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const fd = new FormData(e.target);
    const sel = document.getElementById('unit-subject-select');
    const uni = sel.selectedOptions[0] ? sel.selectedOptions[0].dataset.uni : 'Default';
    const code = encodeURIComponent(fd.get('subject_code'));
    const res = await fetch(
      '/api/subjects/' + code + '/units?university=' + encodeURIComponent(uni), {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        unit_order: Number(fd.get('unit_order')),
        title: fd.get('title')
      }})
    }});
    if (res.ok) {{ location.reload(); }}
    else {{ document.getElementById('unit-status').textContent = await res.text(); }}
  }});
}}

const currForm = document.getElementById('curriculum-form');
if (currForm) {{
  currForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const fd = new FormData(e.target);
    const sel = document.getElementById('curriculum-subject-select');
    const uni = (sel && sel.selectedOptions.length && sel.selectedOptions[0].dataset.uni)
      ? sel.selectedOptions[0].dataset.uni
      : fd.get('university');
    const res = await fetch('/api/curriculum', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        university: uni,
        program: fd.get('program'),
        semester: Number(fd.get('semester')),
        subject_code: fd.get('subject_code'),
        is_elective: fd.get('is_elective') === 'true',
        elective_group: fd.get('elective_group') || null
      }})
    }});
    if (res.ok) {{ location.reload(); }}
    else {{ document.getElementById('curriculum-status').textContent = await res.text(); }}
  }});
}}

async function toggleOfferingElective(id, nextElective) {{
  const res = await fetch('/api/curriculum/' + id, {{
    method: 'PATCH',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ is_elective: nextElective }})
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}}

async function removeOffering(id, code, sem) {{
  const msg = 'Remove ' + code + ' from Sem ' + sem + '? (Slides stay intact.)';
  if (!confirm(msg)) return;
  const res = await fetch('/api/curriculum/' + id, {{ method: 'DELETE' }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}}

async function pollIngestionJob(jobId, statusEl, onDone) {{
  for (let i = 0; i < 300; i++) {{
    const r = await fetch('/api/jobs/' + jobId);
    if (!r.ok) {{
      statusEl.textContent = 'Job check failed: ' + (await r.text());
      return;
    }}
    const j = await r.json();
    statusEl.textContent = 'Status: ' + j.status + ' (' + j.stage + ')...';
    if (j.status === 'completed') {{ onDone(j); return; }}
    if (j.status === 'failed') {{
      statusEl.textContent = 'Failed: ' + (j.error_message || 'Unknown error');
      return;
    }}
    await new Promise(res => setTimeout(res, 1000));
  }}
  statusEl.textContent = 'Still processing in background; refresh shortly.';
}}

const upForm = document.getElementById('upload-form');
if (upForm) {{
  upForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const statusEl = document.getElementById('upload-status');
    statusEl.textContent = 'Uploading & queuing...';
    const fd = new FormData(e.target);
    fd.set('async_mode', 'true');
    const parentId = fd.get('parent_document_id');
    if (!parentId) {{
      fd.delete('parent_document_id');
      if (!fd.has('is_published')) {{ fd.set('is_published', 'false'); }}
    }} else {{
      fd.set('is_published', 'false');
    }}
    if (!fd.get('unit_order')) {{ fd.delete('unit_order'); }}
    const sel = document.getElementById('upload-subject-select');
    if (sel.selectedOptions.length && sel.selectedOptions[0].dataset.uni) {{
      fd.set('university', sel.selectedOptions[0].dataset.uni);
    }}
    const res = await fetch('/api/documents/upload', {{ method: 'POST', body: fd }});
    if (res.status === 202) {{
      const job = await res.json();
      await pollIngestionJob(job.job_id, statusEl, (done) => {{
        window.location.href = '/ui/documents/' + done.document_id;
      }});
    }} else if (res.ok) {{
      const data = await res.json();
      window.location.href = '/ui/documents/' + data.document_id;
    }} else {{
      statusEl.textContent = await res.text();
    }}
  }});
}}

async function toggleDocPublish(docId, nextPub) {{
  const res = await fetch('/api/documents/' + docId, {{
    method: 'PATCH',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ is_published: nextPub }})
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}}

async function deleteDoc(docId, title) {{
  if (!confirm('Delete document "' + title + '" and its rendered slides?')) return;
  const res = await fetch('/api/documents/' + docId, {{ method: 'DELETE' }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}}

const joinForm = document.getElementById('join-invite-form');
if (joinForm) {{
  joinForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const st = document.getElementById('join-invite-status');
    const fd = new FormData(e.target);
    const res = await fetch('/api/workspaces/join-invite', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ code: fd.get('code') }})
    }});
    if (res.ok) {{ location.reload(); }}
    else {{ st.textContent = await res.text(); }}
  }});
}}

const memForm = document.getElementById('member-form');
if (memForm) {{
  memForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const st = document.getElementById('member-status');
    const fd = new FormData(e.target);
    const sem = fd.get('current_semester');
    const res = await fetch('/api/workspaces/' + ACTIVE_WS_ID + '/members', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        email: fd.get('email'),
        full_name: fd.get('full_name') || '',
        password: fd.get('password') || null,
        role: fd.get('role'),
        program: fd.get('program') || null,
        current_semester: sem ? Number(sem) : null
      }})
    }});
    if (res.ok) {{ location.reload(); }}
    else {{ st.textContent = await res.text(); }}
  }});
}}

const instForm = document.getElementById('instructor-form');
if (instForm) {{
  instForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const st = document.getElementById('instructor-status');
    const fd = new FormData(e.target);
    const res = await fetch('/api/workspaces/' + ACTIVE_WS_ID + '/instructors', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        subject_code: fd.get('subject_code'),
        email: fd.get('email')
      }})
    }});
    if (res.ok) {{ location.reload(); }}
    else {{ st.textContent = await res.text(); }}
  }});
}}

async function unassignInstructor(wsId, subjId, userId) {{
  const res = await fetch('/api/workspaces/' + wsId + '/instructors/' + subjId + '/' + userId, {{
    method: 'DELETE'
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}}

const invForm = document.getElementById('invite-form');
if (invForm) {{
  invForm.addEventListener('submit', async (e) => {{
    e.preventDefault();
    const st = document.getElementById('invite-status');
    const fd = new FormData(e.target);
    const maxUses = fd.get('max_uses');
    const res = await fetch('/api/workspaces/' + ACTIVE_WS_ID + '/invites', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        program: fd.get('program'),
        semester: Number(fd.get('semester')),
        code: fd.get('code') || null,
        max_uses: maxUses ? Number(maxUses) : null
      }})
    }});
    if (res.ok) {{ location.reload(); }}
    else {{ st.textContent = await res.text(); }}
  }});
}}

async function revokeInvite(wsId, inviteId) {{
  const res = await fetch('/api/workspaces/' + wsId + '/invites/' + inviteId, {{
    method: 'DELETE'
  }});
  if (res.ok) {{ location.reload(); }}
  else {{ alert(await res.text()); }}
}}

function copyMcpUrl() {{
  const el = document.getElementById('mcp-endpoint-url');
  const msg = document.getElementById('copy-mcp-msg');
  if (!el) return;
  navigator.clipboard?.writeText(el.textContent).then(() => {{
    if (msg) msg.textContent = 'Copied!';
  }});
}}
</script>
"""
    return _layout(
        "Workspace Portal",
        body,
        ctx=ctx,
        quota=quota,
        show_logout=container.settings.org_mode,
    )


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
