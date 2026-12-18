"""Unified portal & legacy admin authentication routes (/login, /signup, /logout)."""

# HTML and CSS templates are intentionally kept as readable markup.
# ruff: noqa: E501

import html
import re
import uuid
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select

from acadmess.api.deps import (
    WORKSPACE_COOKIE_NAME,
    ContainerDep,
    PortalContext,
    resolve_portal_context,
)
from acadmess.api.rate_limits import enforce_account_limit
from acadmess.api.ui.icons import brand_logo_data_uri, icon_brand_logo
from acadmess.auth.admin_sessions import (
    ADMIN_COOKIE_NAME,
    create_admin_session_token,
    verify_admin_session_token,
)
from acadmess.db.models import StudyGroup, StudyGroupInvite, Workspace, WorkspaceInviteCode

router = APIRouter(tags=["portal-auth"])

_SIGNUP_EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


class _AuthFormError(Exception):
    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _safe_next_url(next_url: str | None) -> str:
    if not next_url:
        return "/app"
    cleaned = next_url.strip()
    if (
        cleaned.startswith("/")
        and not cleaned.startswith("//")
        and "\\" not in cleaned
        and not any(ord(char) < 32 or ord(char) == 127 for char in cleaned)
    ):
        parsed = urlsplit(cleaned)
        if not parsed.scheme and not parsed.netloc:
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
    heading: str,
    subtitle: str,
    form_html: str,
    footer_html: str,
    error: str | None = None,
    tagline: str = "Your academic knowledge, everywhere.",
) -> str:
    err_html = f'<div class="err-box" role="alert">{html.escape(error)}</div>' if error else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <link rel="icon" type="image/png" href="{brand_logo_data_uri()}" />
  <title>{html.escape(page_title)} — Acadmess</title>
  <style>
    :root {{
      --bg: #F7F8FC; --card: #ffffff; --border: #e4e7ef;
      --text: #111827; --muted: #667085; --accent: #2563EB; --accent-dark: #1d4ed8;
    }}
    * {{ box-sizing: border-box; }}
    html {{ min-height: 100%; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(ellipse at 50% 0%, rgba(221, 214, 254, .40), transparent 50%), var(--bg);
      color: var(--text); margin: 0; min-height: 100vh; min-height: 100svh;
      display: grid; place-items: center; padding: 32px 18px;
      -webkit-font-smoothing: antialiased;
    }}
    .shell {{ width: 100%; max-width: 464px; }}
    .brand {{
      display: flex; align-items: center; gap: 10px;
      width: fit-content; margin: 0 auto; color: var(--text); text-decoration: none;
      font-weight: 700; font-size: 1.12rem; letter-spacing: -0.02em;
    }}
    .brand-mark {{
      width: 38px; height: 38px; border-radius: 10px; padding: 3px;
      background: #ffffff; border: 1px solid var(--border); display: grid; place-items: center;
    }}
    .tagline {{ margin: 8px 0 22px; color: var(--muted); text-align: center; font-size: .84rem; }}
    .card {{
      background: var(--card); border: 1px solid var(--border);
      border-radius: 16px; padding: 30px;
      box-shadow: 0 14px 36px rgba(30, 41, 59, .07);
    }}
    h1 {{ margin: 0 0 6px; font-size: 1.55rem; line-height: 1.25; letter-spacing: -0.035em; }}
    .sub {{ margin: 0 0 22px; color: var(--muted); font-size: .9rem; line-height: 1.5; }}
    .err-box {{
      background: #fef2f2; border: 1px solid #fecaca; color: #991b1b;
      padding: 10px 12px; border-radius: 9px; margin-bottom: 16px; font-size: .84rem;
    }}
    .field {{ margin-top: 15px; }}
    .field > label {{ display: block; margin: 0 0 6px; font-size: .82rem; font-weight: 600; color: #344054; }}
    .field-error {{ display: block; min-height: 0; margin-top: 4px; color: #b42318; font-size: .75rem; }}
    input[aria-invalid="true"] {{ border-color: #fda29b; }}
    .field-wrap {{ position: relative; }}
    input {{
      display: block; width: 100%; min-height: 44px; padding: 10px 12px;
      border: 1px solid var(--border); border-radius: 9px; font: inherit;
      font-size: .9rem; background: #fff; color: var(--text); transition: border-color .15s, box-shadow .15s;
    }}
    input::placeholder {{ color: #98a2b3; }}
    input:focus {{ outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px rgba(37, 99, 235, .13); }}
    .toggle-pw {{
      position: absolute; right: 7px; top: 50%; transform: translateY(-50%);
      background: transparent; border: 0; color: var(--muted); font: inherit; font-size: .77rem;
      font-weight: 600; cursor: pointer; padding: 6px 7px; border-radius: 6px;
    }}
    .toggle-pw:hover {{ color: var(--accent); background: #f8faff; }}
    button.primary {{
      margin-top: 22px; width: 100%; min-height: 46px; padding: 11px 14px;
      border: 0; border-radius: 9px; background: var(--accent); color: #fff;
      font: inherit; font-weight: 650; font-size: .91rem; cursor: pointer;
      transition: background .15s, transform .15s, opacity .15s;
    }}
    button.primary:hover {{ background: var(--accent-dark); }}
    button.primary:active {{ transform: translateY(1px); }}
    button.primary:disabled {{ opacity: .72; cursor: wait; transform: none; }}
    .foot {{
      margin-top: 18px; font-size: .83rem; color: var(--muted); text-align: center;
      line-height: 1.5;
    }}
    .foot a {{ color: var(--accent); text-decoration: none; font-weight: 600; }}
    .foot a:hover {{ text-decoration: underline; }}
    .optional-invite {{ margin-top: 17px; border-top: 1px solid #eef0f4; padding-top: 14px; }}
    .optional-invite summary {{ color: #475467; cursor: pointer; font-size: .82rem; font-weight: 600; }}
    .optional-invite summary::marker {{ color: var(--accent); }}
    .optional-invite .field {{ margin-top: 11px; }}
    .hint {{ font-size: .76rem; color: var(--muted); margin-top: 6px; line-height: 1.45; }}
    .admin-note {{ color: var(--muted); font-size: .75rem; margin-top: 8px; }}
    @media (max-width: 520px) {{
      body {{ padding: 22px 14px; align-items: start; }}
      .shell {{ max-width: 100%; margin: auto 0; }}
      .tagline {{ margin-bottom: 18px; }}
      .card {{ padding: 23px 20px; border-radius: 14px; }}
      h1 {{ font-size: 1.4rem; }}
    }}
    @media (prefers-reduced-motion: reduce) {{ *, *::before, *::after {{ scroll-behavior: auto !important; transition-duration: .01ms !important; }} }}
  </style>
</head>
<body>
  <div class="shell">
    <a class="brand" href="/">
      <span class="brand-mark">{icon_brand_logo(28)}</span>
      <span>Acadmess</span>
    </a>
    <p class="tagline">{html.escape(tagline)}</p>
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
        toggleBtn.setAttribute('aria-pressed', String(!showing));
        toggleBtn.setAttribute('aria-label', showing ? 'Show password' : 'Hide password');
      }});
    }}
    function validateAuthField(input) {{
      const error = document.getElementById(input.id + '-error');
      let message = '';
      if (input.validity.valueMissing) message = 'This field is required.';
      else if (input.validity.typeMismatch) message = 'Enter a valid email address.';
      else if (input.validity.tooShort) message = 'Use at least ' + input.minLength + ' characters.';
      else if (input.validity.tooLong) message = 'This value is too long.';
      input.setAttribute('aria-invalid', String(Boolean(message)));
      if (error) error.textContent = message;
      return !message;
    }}
    document.querySelectorAll('form.auth-form').forEach(form => {{
      form.querySelectorAll('input:not([type="hidden"])').forEach(input => {{
        input.addEventListener('input', () => validateAuthField(input));
        input.addEventListener('blur', () => {{ if (input.value || input.required) validateAuthField(input); }});
      }});
      form.addEventListener('submit', event => {{
        const fields = Array.from(form.querySelectorAll('input:not([type="hidden"])'));
        const invalid = fields.filter(input => !validateAuthField(input));
        if (invalid.length || !form.checkValidity()) {{
          event.preventDefault();
          invalid[0]?.focus();
          form.reportValidity();
          return;
        }}
        const submit = form.querySelector('button[type="submit"]');
        if (!submit || submit.disabled) {{ event.preventDefault(); return; }}
        submit.disabled = true;
        submit.setAttribute('aria-busy', 'true');
        submit.textContent = submit.dataset.loadingText || 'Please wait…';
      }});
    }});
  </script>
</body>
</html>"""


def _render_portal_login_html(error: str | None = None, *, next_url: str = "/app") -> str:
    safe_next = html.escape(_safe_next_url(next_url))
    signup_next = quote(_safe_next_url(next_url), safe="")
    form_html = f"""
      <form class="auth-form" id="login-form" method="post" action="/login" autocomplete="on">
        <input type="hidden" name="next" value="{safe_next}" />
        <div class="field">
          <label for="email">Email address</label>
          <input id="email" type="email" name="email" required autocomplete="email"
            inputmode="email" spellcheck="false" placeholder="you@example.com"
            aria-describedby="email-error" />
          <span class="field-error" id="email-error" aria-live="polite"></span>
        </div>
        <div class="field">
          <label for="password">Password</label>
          <div class="field-wrap">
            <input id="password" type="password" name="password" required
              autocomplete="current-password" style="padding-right:64px;" aria-describedby="password-error" />
            <button type="button" class="toggle-pw" id="toggle-pw" aria-controls="password"
              aria-pressed="false" aria-label="Show password">Show</button>
          </div>
          <span class="field-error" id="password-error" aria-live="polite"></span>
        </div>
        <button type="submit" class="primary" id="submit-btn" data-loading-text="Signing in…">Sign In</button>
      </form>"""
    footer_html = f'New to Acadmess? <a href="/signup?next={signup_next}">Create Account</a>'
    return _render_auth_shell(
        page_title="Sign In",
        heading="Welcome back",
        subtitle="Sign in to access your academic workspace.",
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
    login_next = quote(_safe_next_url(next_url), safe="")
    invite_open = " open" if invite_code else ""
    form_html = f"""
      <form class="auth-form" id="signup-form" method="post" action="/signup" autocomplete="on">
        <input type="hidden" name="next" value="{safe_next}" />
        <div class="field">
          <label for="full_name">Full name</label>
          <input id="full_name" name="full_name" required autocomplete="name" maxlength="200"
            value="{html.escape(full_name)}" placeholder="Your name" aria-describedby="full_name-error" />
          <span class="field-error" id="full_name-error" aria-live="polite"></span>
        </div>
        <div class="field">
          <label for="email">Email address</label>
          <input id="email" type="email" name="email" required autocomplete="email"
            inputmode="email" spellcheck="false" maxlength="320"
            value="{html.escape(email)}" placeholder="you@example.com" aria-describedby="email-error" />
          <span class="field-error" id="email-error" aria-live="polite"></span>
        </div>
        <div class="field">
          <label for="password">Password</label>
          <div class="field-wrap">
            <input id="password" type="password" name="password" required minlength="8"
              autocomplete="new-password" maxlength="1024"
              aria-describedby="password-hint password-error" style="padding-right:64px;" />
            <button type="button" class="toggle-pw" id="toggle-pw" aria-controls="password"
              aria-pressed="false" aria-label="Show password">Show</button>
          </div>
          <span class="field-error" id="password-error" aria-live="polite"></span>
          <div class="hint" id="password-hint">Use at least 8 characters.</div>
        </div>
        <details class="optional-invite"{invite_open}>
          <summary>Have a university invite code? <span>(optional)</span></summary>
          <div class="field">
            <label for="invite_code">University invite code</label>
            <input id="invite_code" name="invite_code" autocomplete="off" maxlength="120"
              value="{html.escape(invite_code)}" placeholder="Enter invite code" />
            <div class="hint">You can create a personal workspace without joining a university.</div>
          </div>
        </details>
        <button type="submit" class="primary" data-loading-text="Creating account…">Create Account</button>
      </form>"""
    footer_html = f'Already have an account? <a href="/login?next={login_next}">Sign In</a>'
    return _render_auth_shell(
        page_title="Create Account",
        heading="Create your account",
        subtitle="Start a personal academic workspace for your course materials.",
        form_html=form_html,
        footer_html=footer_html,
        error=error,
    )


def _render_admin_login_html(error: str | None = None, *, next_url: str = "/app") -> str:
    safe_next = html.escape(_safe_next_url(next_url))
    form_html = f"""
      <form class="auth-form" id="login-form" method="post" action="/admin/login" autocomplete="on">
        <input type="hidden" name="next" value="{safe_next}" />
        <div class="field">
          <label for="email">Faculty or admin email</label>
          <input id="email" type="email" name="email" required autocomplete="username"
            inputmode="email" spellcheck="false" placeholder="admin@university.edu"
            aria-describedby="email-error" />
          <span class="field-error" id="email-error" aria-live="polite"></span>
        </div>
        <div class="field">
          <label for="password">Password</label>
          <div class="field-wrap">
            <input id="password" type="password" name="password" required
              autocomplete="current-password" style="padding-right:64px;" aria-describedby="password-error" />
            <button type="button" class="toggle-pw" id="toggle-pw" aria-controls="password"
              aria-pressed="false" aria-label="Show password">Show</button>
          </div>
          <span class="field-error" id="password-error" aria-live="polite"></span>
        </div>
        <button type="submit" class="primary" id="submit-btn" data-loading-text="Signing in…">Sign In</button>
      </form>"""
    footer_html = (
        'Personal user, teacher, or student? <a href="/login">Use the Unified Portal Login</a>'
    )
    return _render_auth_shell(
        page_title="Faculty & Admin Login",
        heading="Faculty and admin sign in",
        subtitle=(
            "Manage university courses, units, semester electives, "
            "document versions, and slide inspection."
        ),
        form_html=form_html,
        footer_html=footer_html,
        error=error,
        tagline="Secure access to university course management.",
    )


@router.get("/login", response_class=HTMLResponse, response_model=None)
def portal_login_page(
    container: ContainerDep,
    next: str = Query(default="/app"),
) -> HTMLResponse | RedirectResponse:
    if container.settings.deployment_mode == "local":
        return RedirectResponse(url="/app", status_code=status.HTTP_303_SEE_OTHER)
    return HTMLResponse(content=_render_portal_login_html(next_url=next))


@router.post("/login", response_model=None)
def portal_login_submit(
    request: Request,
    container: ContainerDep,
    email: Annotated[str, Form(...)],
    password: Annotated[str, Form(...)],
    next: Annotated[str, Form()] = "/app",
) -> HTMLResponse | RedirectResponse:
    if container.settings.deployment_mode == "local":
        return RedirectResponse(url="/app", status_code=status.HTTP_303_SEE_OTHER)
    enforce_account_limit(request, "auth", email)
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


@router.get("/signup", response_class=HTMLResponse, response_model=None)
def portal_signup_page(
    container: ContainerDep,
    next: str = Query(default="/app"),
    code: str = Query(default=""),
) -> HTMLResponse | RedirectResponse:
    if container.settings.deployment_mode == "local":
        return RedirectResponse(
            url="/app",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return HTMLResponse(content=_render_signup_html(next_url=next, invite_code=code))


@router.post("/signup", response_model=None)
def portal_signup_submit(
    request: Request,
    container: ContainerDep,
    full_name: Annotated[str, Form(...)],
    email: Annotated[str, Form(...)],
    password: Annotated[str, Form(...)],
    invite_code: Annotated[str, Form()] = "",
    next: Annotated[str, Form()] = "/app",
) -> HTMLResponse | RedirectResponse:
    if container.settings.deployment_mode == "local":
        return RedirectResponse(
            url="/app",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    enforce_account_limit(request, "auth", email)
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
    clean_name = full_name.strip()
    clean_email = email.strip()
    validation_error = None
    if not clean_name:
        validation_error = "Enter your full name."
    elif len(clean_name) > 200:
        validation_error = "Full name must be 200 characters or fewer."
    elif len(clean_email) > 320 or not _SIGNUP_EMAIL_RE.fullmatch(clean_email):
        validation_error = "Enter a valid email address."
    elif len(password) > 1024:
        validation_error = "Password must be 1024 characters or fewer."
    if validation_error:
        return HTMLResponse(
            content=_render_signup_html(
                validation_error,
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
                error_message = str(exc)
                if cleaned_code and code_status != status.HTTP_409_CONFLICT:
                    error_message = "Invite code is invalid or unavailable."
                raise _AuthFormError(error_message, code_status) from exc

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
def portal_logout(container: ContainerDep) -> RedirectResponse:
    target = "/app" if container.settings.deployment_mode == "local" else "/login"
    resp = RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(ADMIN_COOKIE_NAME)
    resp.delete_cookie(WORKSPACE_COOKIE_NAME)
    return resp


def _resolve_join_invite(container: ContainerDep, code: str) -> tuple[str | None, str | None]:
    """Return (target_name, error_message) for a join-link preview without leaking content."""
    cleaned = code.strip().upper()
    if not cleaned:
        return None, "Invite code is missing."
    with container.session_provider() as session:
        grp_inv = session.scalar(select(StudyGroupInvite).where(StudyGroupInvite.code == cleaned))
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

        inv = session.scalar(select(WorkspaceInviteCode).where(WorkspaceInviteCode.code == cleaned))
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


@router.get("/join", response_class=HTMLResponse, response_model=None)
def portal_join_page(
    request: Request,
    container: ContainerDep,
    code: str = Query(default=""),
) -> HTMLResponse:
    if container.settings.deployment_mode == "local":
        return RedirectResponse(url="/app", status_code=status.HTTP_303_SEE_OTHER)
    cleaned = code.strip().upper()
    ws_name, err = _resolve_join_invite(container, cleaned)
    cookie = request.cookies.get(ADMIN_COOKIE_NAME)
    claims = (
        verify_admin_session_token(cookie, container.settings.session_secret) if cookie else None
    )

    if err or ws_name is None:
        return HTMLResponse(
            content=_render_auth_shell(
                page_title="Join Workspace",
                heading="Invite Link Unavailable",
                subtitle="This invite link cannot be used right now.",
                error="Invite code is invalid or unavailable.",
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
                heading=f"Join {ws_name}",
                subtitle="You're signed in. Confirm below to join and access shared materials.",
                form_html=form_html,
                footer_html='<a href="/app">Cancel and return to dashboard</a>',
            )
        )

    next_join = quote(f"/join?code={cleaned}", safe="")
    form_html = f"""
<div style="display:flex;flex-direction:column;gap:10px;">
  <a href="/signup?code={quote(cleaned, safe="")}"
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
    if container.settings.deployment_mode == "local":
        return RedirectResponse(url="/app", status_code=status.HTTP_303_SEE_OTHER)
    ctx = resolve_portal_context(request, container)
    enforce_account_limit(
        request,
        "invite",
        str(ctx.user.id)
        if ctx.user is not None
        else request.client.host
        if request.client
        else "unknown",
    )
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
                select(StudyGroupInvite).where(StudyGroupInvite.code == code.strip().upper())
            )
            if grp_inv is not None:
                grp, _gm = container.group_service.join_by_code(session, code=code, user=user)
                redirect_url = f"/ui/groups/{grp.id}"
            else:
                mem = container.workspace_service.redeem_invite_code(session, code=code, user=user)
                target_ws_id = mem.workspace_id
        except ValueError:
            return HTMLResponse(
                content=_render_auth_shell(
                    page_title="Join Workspace",
                    heading="Could not join workspace",
                    subtitle="Check the invite code and try again.",
                    error="Invite code is invalid or unavailable.",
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


@router.get("/admin/login", response_class=HTMLResponse, response_model=None)
def admin_login_page(
    container: ContainerDep, next: str = Query(default="/app")
) -> HTMLResponse | RedirectResponse:
    if container.settings.deployment_mode == "local":
        return RedirectResponse(url="/app", status_code=status.HTTP_303_SEE_OTHER)
    return HTMLResponse(content=_render_admin_login_html(next_url=next))


@router.post("/admin/login", response_model=None)
def admin_login_submit(
    request: Request,
    container: ContainerDep,
    email: Annotated[str, Form(...)],
    password: Annotated[str, Form(...)],
    next: Annotated[str, Form()] = "/app",
) -> HTMLResponse | RedirectResponse:
    if container.settings.deployment_mode == "local":
        return RedirectResponse(url="/app", status_code=status.HTTP_303_SEE_OTHER)
    enforce_account_limit(request, "auth", email)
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
def admin_logout(container: ContainerDep) -> RedirectResponse:
    target = "/app" if container.settings.deployment_mode == "local" else "/admin/login"
    resp = RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(ADMIN_COOKIE_NAME)
    resp.delete_cookie(WORKSPACE_COOKIE_NAME)
    return resp
