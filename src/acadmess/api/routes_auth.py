"""Unified portal & legacy admin authentication routes (/login, /signup, /logout)."""

import html
import uuid
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select

from acadmess.api.deps import (
    WORKSPACE_COOKIE_NAME,
    ContainerDep,
    PortalContext,
    resolve_portal_context,
)
from acadmess.api.ui.icons import icon_book
from acadmess.auth.admin_sessions import (
    ADMIN_COOKIE_NAME,
    create_admin_session_token,
    verify_admin_session_token,
)
from acadmess.db.models import StudyGroup, StudyGroupInvite, Workspace, WorkspaceInviteCode

router = APIRouter(tags=["portal-auth"])


class _AuthFormError(Exception):
    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _safe_next_url(next_url: str | None) -> str:
    if not next_url:
        return "/app"
    cleaned = next_url.strip()
    if cleaned.startswith("/") and not cleaned.startswith("//"):
        return cleaned
    return "/app"


def _set_session_cookie(resp: RedirectResponse, *, token: str, secure: bool) -> None:
    resp.set_cookie(
        key=ADMIN_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=43200,
    )


def _render_auth_shell(
    *,
    page_title: str,
    pill: str,
    heading: str,
    subtitle: str,
    form_html: str,
    footer_html: str,
    error: str | None = None,
) -> str:
    err_html = f'<div class="err-box">{html.escape(error)}</div>' if error else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(page_title)} — Acadmess</title>
  <style>
    :root {{
      --bg: #f9fafb; --card: #ffffff; --border: #e5e7eb;
      --text: #111827; --muted: #6b7280; --accent: #2563eb; --accent-dark: #1d4ed8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text); margin: 0; min-height: 100vh;
      display: grid; place-items: center; padding: 20px;
      -webkit-font-smoothing: antialiased;
    }}
    .shell {{ width: 100%; max-width: 448px; }}
    .brand {{
      display: flex; align-items: center; gap: 10px;
      margin-bottom: 16px; font-weight: 700; font-size: 1.12rem; letter-spacing: -0.01em;
    }}
    .brand-mark {{
      width: 30px; height: 30px; border-radius: 8px;
      background: #eff6ff; color: var(--accent); display: grid; place-items: center;
    }}
    .pill {{
      background: #eff6ff; color: #1e40af; font-size: 0.71rem;
      padding: 3px 9px; border-radius: 999px; font-weight: 700; letter-spacing: 0.02em;
    }}
    .card {{
      background: var(--card); border: 1px solid var(--border);
      border-radius: 12px; padding: 28px;
      box-shadow: 0 1px 3px rgba(17, 24, 39, 0.05);
    }}
    h1 {{ margin: 0 0 6px; font-size: 1.35rem; letter-spacing: -0.02em; }}
    .sub {{ margin: 0 0 18px; color: var(--muted); font-size: 0.9rem; line-height: 1.45; }}
    .err-box {{
      background: #fef2f2; border: 1px solid #fecaca; color: #991b1b;
      padding: 10px 12px; border-radius: 8px; margin-bottom: 14px; font-size: 0.88rem;
    }}
    label {{
      display: block; font-size: 0.82rem; font-weight: 600;
      margin: 12px 0 5px; color: #4b5563;
    }}
    .pw-wrap {{ position: relative; }}
    input {{
      width: 100%; padding: 9px 12px; border: 1px solid var(--border);
      border-radius: 8px; font: inherit; background: #fff; color: var(--text);
    }}
    input:focus {{ outline: 2px solid #bfdbfe; border-color: var(--accent); }}
    .toggle-pw {{
      position: absolute; right: 8px; top: 50%; transform: translateY(-50%);
      background: transparent; border: 0; color: var(--muted); font-size: 0.78rem;
      font-weight: 600; cursor: pointer; padding: 4px 6px; width: auto; margin: 0;
    }}
    button.primary {{
      margin-top: 18px; width: 100%; padding: 10px; border: 0; border-radius: 8px;
      background: var(--accent); color: #fff; font-weight: 600; font-size: 0.93rem;
      cursor: pointer;
    }}
    button.primary:hover {{ background: var(--accent-dark); }}
    button.primary:disabled {{ opacity: 0.7; cursor: wait; }}
    .foot {{
      margin-top: 16px; font-size: 0.83rem; color: var(--muted); text-align: center;
      line-height: 1.5;
    }}
    .foot a {{ color: var(--accent); text-decoration: none; font-weight: 600; }}
    .hint {{ font-size: 0.78rem; color: var(--muted); margin-top: 4px; }}
  </style>
</head>
<body>
  <div class="shell">
    <a class="brand" href="/" style="text-decoration:none;color:inherit;">
      <span class="brand-mark">{icon_book(18)}</span>
      <span>Acadmess</span>
      <span class="pill">{html.escape(pill)}</span>
    </a>
    <div class="card">
      <h1>{html.escape(heading)}</h1>
      <p class="sub">{html.escape(subtitle)}</p>
      {err_html}
      {form_html}
      <div class="foot">{footer_html}</div>
    </div>
  </div>
  <script>
    const pwInput = document.getElementById('password');
    const toggleBtn = document.getElementById('toggle-pw');
    if (pwInput && toggleBtn) {{
      toggleBtn.addEventListener('click', () => {{
        const showing = pwInput.type === 'text';
        pwInput.type = showing ? 'password' : 'text';
        toggleBtn.textContent = showing ? 'Show' : 'Hide';
      }});
    }}
  </script>
</body>
</html>"""


def _render_portal_login_html(error: str | None = None, *, next_url: str = "/app") -> str:
    safe_next = html.escape(_safe_next_url(next_url))
    form_html = f"""
      <form id="login-form" method="post" action="/login">
        <input type="hidden" name="next" value="{safe_next}" />
        <label for="email">Email</label>
        <input id="email" type="email" name="email" required autocomplete="username"
          placeholder="you@university.edu" />
        <label for="password">Password</label>
        <div class="pw-wrap">
          <input id="password" type="password" name="password" required
            autocomplete="current-password" style="padding-right:58px;" />
          <button type="button" class="toggle-pw" id="toggle-pw">Show</button>
        </div>
        <button type="submit" class="primary" id="submit-btn">Sign In</button>
      </form>"""
    footer_html = (
        'New to Acadmess? <a href="/signup">Create a free Personal Workspace</a>'
        '<br />Connect your account to ChatGPT or Claude via OAuth from inside your workspace.'
    )
    return _render_auth_shell(
        page_title="Sign In",
        pill="PERSONAL & UNIVERSITY PORTAL",
        heading="Sign in to Acadmess",
        subtitle="Manage your Personal study library, University courses, or enrolled materials.",
        form_html=form_html,
        footer_html=footer_html,
        error=error,
    )


def _render_signup_html(
    error: str | None = None,
    *,
    next_url: str = "/app",
    full_name: str = "",
    email: str = "",
    invite_code: str = "",
) -> str:
    safe_next = html.escape(_safe_next_url(next_url))
    form_html = f"""
      <form id="signup-form" method="post" action="/signup">
        <input type="hidden" name="next" value="{safe_next}" />
        <label for="full_name">Full Name</label>
        <input id="full_name" name="full_name" required value="{html.escape(full_name)}"
          placeholder="Aarav Sharma" />
        <label for="email">Email</label>
        <input id="email" type="email" name="email" required autocomplete="email"
          value="{html.escape(email)}" placeholder="aarav@example.com" />
        <label for="password">Password (min 8 characters)</label>
        <div class="pw-wrap">
          <input id="password" type="password" name="password" required minlength="8"
            autocomplete="new-password" style="padding-right:58px;" />
          <button type="button" class="toggle-pw" id="toggle-pw">Show</button>
        </div>
        <label for="invite_code">University Student Invite Code (optional)</label>
        <input id="invite_code" name="invite_code" value="{html.escape(invite_code)}"
          placeholder="e.g. UNIA-S5-A1B2C3" />
        <div class="hint">
          Leave blank for a private Personal Workspace (100 MB free), or enter an admin-issued
          invite code to also join your university semester.
        </div>
        <button type="submit" class="primary">Create Workspace Account</button>
      </form>"""
    footer_html = 'Already have an account? <a href="/login">Sign in</a>'
    return _render_auth_shell(
        page_title="Create Account",
        pill="ACADMESS PERSONAL + UNIVERSITY",
        heading="Create your Acadmess account",
        subtitle=(
            "Get a private Personal Workspace to upload PDFs, PPTs, "
            "and notes for ChatGPT or Claude."
        ),
        form_html=form_html,
        footer_html=footer_html,
        error=error,
    )


def _render_admin_login_html(error: str | None = None, *, next_url: str = "/app") -> str:
    safe_next = html.escape(_safe_next_url(next_url))
    form_html = f"""
      <form id="login-form" method="post" action="/admin/login">
        <input type="hidden" name="next" value="{safe_next}" />
        <label for="email">Faculty / Admin Email</label>
        <input id="email" type="email" name="email" required autocomplete="username"
          placeholder="admin@uni.edu" />
        <label for="password">Password</label>
        <div class="pw-wrap">
          <input id="password" type="password" name="password" required
            autocomplete="current-password" style="padding-right:58px;" />
          <button type="button" class="toggle-pw" id="toggle-pw">Show</button>
        </div>
        <button type="submit" class="primary" id="submit-btn">Sign In</button>
      </form>"""
    footer_html = (
        'Personal user, teacher, or student? <a href="/login">Use the Unified Portal Login</a>'
    )
    return _render_auth_shell(
        page_title="Faculty & Admin Login",
        pill="FACULTY & ADMIN PORTAL",
        heading="Acadmess Admin Login",
        subtitle=(
            "Manage university courses, units, semester electives, "
            "document versions, and slide inspection."
        ),
        form_html=form_html,
        footer_html=footer_html,
        error=error,
    )


@router.get("/login", response_class=HTMLResponse)
def portal_login_page(next: str = Query(default="/app")) -> HTMLResponse:
    return HTMLResponse(content=_render_portal_login_html(next_url=next))


@router.post("/login", response_model=None)
def portal_login_submit(
    container: ContainerDep,
    email: Annotated[str, Form(...)],
    password: Annotated[str, Form(...)],
    next: Annotated[str, Form()] = "/app",
) -> HTMLResponse | RedirectResponse:
    target = _safe_next_url(next)
    try:
        with container.session_provider() as session:
            user = container.user_service.authenticate(session, email=email, password=password)
            if user is None:
                raise _AuthFormError("Invalid email or password.", status.HTTP_401_UNAUTHORIZED)
            if user.role == "personal":
                container.workspace_service.ensure_personal_workspace(
                    session, user, settings=container.settings
                )
            memberships = container.workspace_service.list_user_workspaces(
                session, user.id, active_only=True
            )
            if not memberships and user.role != "admin":
                raise _AuthFormError(
                    "No active workspace membership found for this account.",
                    status.HTTP_403_FORBIDDEN,
                )
            token = create_admin_session_token(
                user_id=user.id,
                role=user.role,
                secret=container.settings.session_secret,
            )
    except _AuthFormError as exc:
        return HTMLResponse(
            content=_render_portal_login_html(exc.message, next_url=target),
            status_code=exc.status_code,
        )

    resp = RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
    _set_session_cookie(resp, token=token, secure=(container.settings.env_mode == "production"))
    resp.delete_cookie(WORKSPACE_COOKIE_NAME)
    return resp


@router.get("/signup", response_class=HTMLResponse)
def portal_signup_page(
    next: str = Query(default="/app"), code: str = Query(default="")
) -> HTMLResponse:
    return HTMLResponse(content=_render_signup_html(next_url=next, invite_code=code))


@router.post("/signup", response_model=None)
def portal_signup_submit(
    container: ContainerDep,
    full_name: Annotated[str, Form(...)],
    email: Annotated[str, Form(...)],
    password: Annotated[str, Form(...)],
    invite_code: Annotated[str, Form()] = "",
    next: Annotated[str, Form()] = "/app",
) -> HTMLResponse | RedirectResponse:
    target = _safe_next_url(next)
    cleaned_code = invite_code.strip()
    if len(password) < 8:
        return HTMLResponse(
            content=_render_signup_html(
                "Password must be at least 8 characters long.",
                next_url=target,
                full_name=full_name,
                email=email,
                invite_code=invite_code,
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    selected_ws_id: uuid.UUID | None = None
    try:
        with container.session_provider() as session:
            try:
                user = container.user_service.create_user(
                    session,
                    email=email,
                    password=password,
                    full_name=full_name,
                    role="personal",
                )
                personal_ws = container.workspace_service.ensure_personal_workspace(
                    session, user, settings=container.settings
                )
                selected_ws_id = personal_ws.id
                if cleaned_code:
                    grp_inv = session.scalar(
                        select(StudyGroupInvite).where(
                            StudyGroupInvite.code == cleaned_code.upper()
                        )
                    )
                    if grp_inv is not None:
                        grp, _gm = container.group_service.join_by_code(
                            session, code=cleaned_code, user=user
                        )
                        if target == "/app":
                            target = f"/ui/groups/{grp.id}"
                    else:
                        mem = container.workspace_service.redeem_invite_code(
                            session, code=cleaned_code, user=user
                        )
                        if mem.role == "student":
                            user.role = "student"
                        selected_ws_id = mem.workspace_id
            except ValueError as exc:
                code_status = (
                    status.HTTP_409_CONFLICT
                    if "already exists" in str(exc).lower()
                    else status.HTTP_400_BAD_REQUEST
                )
                raise _AuthFormError(str(exc), code_status) from exc

            token = create_admin_session_token(
                user_id=user.id,
                role=user.role,
                secret=container.settings.session_secret,
            )
    except _AuthFormError as exc:
        return HTMLResponse(
            content=_render_signup_html(
                exc.message,
                next_url=target,
                full_name=full_name,
                email=email,
                invite_code=invite_code,
            ),
            status_code=exc.status_code,
        )

    resp = RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
    _set_session_cookie(resp, token=token, secure=(container.settings.env_mode == "production"))
    if selected_ws_id is not None:
        resp.set_cookie(
            key=WORKSPACE_COOKIE_NAME,
            value=str(selected_ws_id),
            httponly=True,
            samesite="lax",
            secure=(container.settings.env_mode == "production"),
            max_age=43200,
        )
    return resp


@router.get("/logout")
@router.post("/logout")
def portal_logout() -> RedirectResponse:
    resp = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(ADMIN_COOKIE_NAME)
    resp.delete_cookie(WORKSPACE_COOKIE_NAME)
    return resp


def _resolve_join_invite(container: ContainerDep, code: str) -> tuple[str | None, str | None]:
    """Return (target_name, error_message) for a join-link preview without leaking content."""
    cleaned = code.strip().upper()
    if not cleaned:
        return None, "Invite code is missing."
    with container.session_provider() as session:
        grp_inv = session.scalar(
            select(StudyGroupInvite).where(StudyGroupInvite.code == cleaned)
        )
        if grp_inv is not None:
            if not grp_inv.is_active:
                return None, "Invite code is invalid or inactive."
            now = datetime.now(UTC)
            exp = (
                grp_inv.expires_at.replace(tzinfo=UTC)
                if grp_inv.expires_at.tzinfo is None
                else grp_inv.expires_at
            )
            if exp <= now:
                return None, "This group invite code has expired — ask a member for today's code."
            grp = session.scalar(select(StudyGroup).where(StudyGroup.id == grp_inv.group_id))
            if grp is None or not grp.is_active:
                return None, "Target study group is inactive."
            return grp.name, None

        inv = session.scalar(
            select(WorkspaceInviteCode).where(WorkspaceInviteCode.code == cleaned)
        )
        if inv is None or not inv.is_active:
            return None, "Invite code is invalid or inactive."
        now = datetime.now(UTC)
        if inv.expires_at is not None:
            exp = (
                inv.expires_at.replace(tzinfo=UTC)
                if inv.expires_at.tzinfo is None
                else inv.expires_at
            )
            if exp <= now:
                return None, "This invite code has expired — ask a member for today's code."
        if inv.max_uses is not None and inv.used_count >= inv.max_uses:
            return None, "This invite code has reached its usage limit."
        ws = session.scalar(select(Workspace).where(Workspace.id == inv.workspace_id))
        if ws is None or not ws.is_active:
            return None, "Target workspace is inactive."
        return ws.name, None


@router.get("/join", response_class=HTMLResponse)
def portal_join_page(
    request: Request,
    container: ContainerDep,
    code: str = Query(default=""),
) -> HTMLResponse:
    cleaned = code.strip().upper()
    ws_name, err = _resolve_join_invite(container, cleaned)
    cookie = request.cookies.get(ADMIN_COOKIE_NAME)
    claims = (
        verify_admin_session_token(cookie, container.settings.session_secret)
        if cookie
        else None
    )

    if err or ws_name is None:
        return HTMLResponse(
            content=_render_auth_shell(
                page_title="Join Workspace",
                pill="Study Group / Workspace Invite",
                heading="Invite Link Unavailable",
                subtitle="This invite link cannot be used right now.",
                error=err or "Invalid invite code.",
                form_html=(
                    '<a href="/app" style="color:var(--accent);font-weight:600;">'
                    "Go to Dashboard</a>"
                ),
                footer_html='Need a new account? <a href="/signup">Sign up</a>',
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if claims is not None:
        form_html = f"""
<form method="post" action="/join">
  <input type="hidden" name="code" value="{html.escape(cleaned)}" />
  <button type="submit" class="primary">Join &amp; Open {html.escape(ws_name)}</button>
</form>"""
        return HTMLResponse(
            content=_render_auth_shell(
                page_title=f"Join {ws_name}",
                pill="Workspace Invitation",
                heading=f"Join {ws_name}",
                subtitle="You're signed in. Confirm below to join and access shared materials.",
                form_html=form_html,
                footer_html='<a href="/app">Cancel and return to dashboard</a>',
            )
        )

    next_join = quote(f"/join?code={cleaned}", safe="")
    form_html = f"""
<div style="display:flex;flex-direction:column;gap:10px;">
  <a href="/signup?code={quote(cleaned, safe='')}"
    style="display:block;text-align:center;padding:10px;border-radius:8px;
           background:var(--accent);color:#fff;font-weight:600;text-decoration:none;">
    Create Free Account &amp; Join
  </a>
  <a href="/login?next={next_join}"
    style="display:block;text-align:center;padding:10px;border-radius:8px;
           border:1px solid var(--border);color:var(--text);font-weight:600;text-decoration:none;">
    Already have an account? Sign in to join
  </a>
</div>"""
    return HTMLResponse(
        content=_render_auth_shell(
            page_title=f"Join {ws_name}",
            pill="Workspace Invitation",
            heading=f"You're invited to {ws_name}",
            subtitle=(
                "Sign in with your existing Acadmess account or create a free account to join."
            ),
            form_html=form_html,
            footer_html='<a href="/">Back to Acadmess</a>',
        )
    )


@router.post("/join", response_model=None)
def portal_join_submit(
    request: Request,
    container: ContainerDep,
    code: Annotated[str, Form(...)],
) -> HTMLResponse | RedirectResponse:
    ctx = resolve_portal_context(request, container)
    if ctx.user is None:
        return RedirectResponse(
            url=f"/login?next={quote(f'/join?code={code.strip()}', safe='')}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    redirect_url = "/app"
    target_ws_id: uuid.UUID | None = None
    with container.session_provider() as session:
        user = container.user_service.get_by_id(session, ctx.user.id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        try:
            grp_inv = session.scalar(
                select(StudyGroupInvite).where(
                    StudyGroupInvite.code == code.strip().upper()
                )
            )
            if grp_inv is not None:
                grp, _gm = container.group_service.join_by_code(
                    session, code=code, user=user
                )
                redirect_url = f"/ui/groups/{grp.id}"
            else:
                mem = container.workspace_service.redeem_invite_code(
                    session, code=code, user=user
                )
                target_ws_id = mem.workspace_id
        except ValueError as exc:
            return HTMLResponse(
                content=_render_auth_shell(
                    page_title="Join Workspace",
                    pill="Workspace Invitation",
                    heading="Could not join workspace",
                    subtitle="Check the invite code and try again.",
                    error=str(exc),
                    form_html='<a href="/app">Return to dashboard</a>',
                    footer_html="",
                ),
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    resp = RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)
    if target_ws_id is not None:
        resp.set_cookie(
            key=WORKSPACE_COOKIE_NAME,
            value=str(target_ws_id),
            httponly=True,
            samesite="lax",
            secure=(container.settings.env_mode == "production"),
            max_age=43200,
        )
    return resp


@router.post("/portal/switch-workspace")
def switch_portal_workspace(
    request: Request,
    container: ContainerDep,
    workspace_id: Annotated[str, Form(...)],
) -> RedirectResponse:
    ctx: PortalContext = resolve_portal_context(request, container)
    try:
        target_id = uuid.UUID(workspace_id.strip())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid workspace_id."
        ) from exc

    if not any(ws.id == target_id for ws, _mem in ctx.memberships):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of the requested workspace.",
        )

    resp = RedirectResponse(url="/app", status_code=status.HTTP_303_SEE_OTHER)
    resp.set_cookie(
        key=WORKSPACE_COOKIE_NAME,
        value=str(target_id),
        httponly=True,
        samesite="lax",
        secure=(container.settings.env_mode == "production"),
        max_age=43200,
    )
    return resp


@router.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(next: str = Query(default="/app")) -> HTMLResponse:
    return HTMLResponse(content=_render_admin_login_html(next_url=next))


@router.post("/admin/login", response_model=None)
def admin_login_submit(
    container: ContainerDep,
    email: Annotated[str, Form(...)],
    password: Annotated[str, Form(...)],
    next: Annotated[str, Form()] = "/app",
) -> HTMLResponse | RedirectResponse:
    target = _safe_next_url(next)
    with container.session_provider() as session:
        user = container.user_service.authenticate(session, email=email, password=password)
        if user is None:
            return HTMLResponse(
                content=_render_admin_login_html("Invalid email or password.", next_url=target),
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        if user.role != "admin":
            return HTMLResponse(
                content=_render_admin_login_html(
                    "Admin privileges required to access the faculty dashboard.",
                    next_url=target,
                ),
                status_code=status.HTTP_403_FORBIDDEN,
            )
        token = create_admin_session_token(
            user_id=user.id,
            role=user.role,
            secret=container.settings.session_secret,
        )

    resp = RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
    _set_session_cookie(resp, token=token, secure=(container.settings.env_mode == "production"))
    resp.delete_cookie(WORKSPACE_COOKIE_NAME)
    return resp


@router.get("/admin/logout")
@router.post("/admin/logout")
def admin_logout() -> RedirectResponse:
    resp = RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(ADMIN_COOKIE_NAME)
    resp.delete_cookie(WORKSPACE_COOKIE_NAME)
    return resp
