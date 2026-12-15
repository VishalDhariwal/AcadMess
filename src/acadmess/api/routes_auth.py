"""Admin authentication routes (/admin/login, /admin/logout)."""

import html
from typing import Annotated

from fastapi import APIRouter, Form, Query, status
from fastapi.responses import HTMLResponse, RedirectResponse

from acadmess.api.deps import ContainerDep
from acadmess.auth.admin_sessions import ADMIN_COOKIE_NAME, create_admin_session_token

router = APIRouter(tags=["admin-auth"])


def _safe_next_url(next_url: str | None) -> str:
    if not next_url:
        return "/"
    cleaned = next_url.strip()
    if cleaned.startswith("/") and not cleaned.startswith("//"):
        return cleaned
    return "/"


def _render_login_html(error: str | None = None, *, next_url: str = "/") -> str:
    err_html = (
        f'<div class="err-box">{html.escape(error)}</div>'
        if error
        else ""
    )
    safe_next = html.escape(_safe_next_url(next_url))
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Faculty &amp; Admin Login — Acadmess</title>
  <style>
    :root {{
      --bg: #f3f6fb; --card: #ffffff; --border: #dde3ee;
      --text: #141c2b; --muted: #5b677d; --accent: #2563eb; --accent-dark: #1d4ed8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: radial-gradient(circle at top right, #e8f0ff 0%, var(--bg) 52%);
      color: var(--text); margin: 0; min-height: 100vh;
      display: grid; place-items: center; padding: 20px;
    }}
    .shell {{ width: 100%; max-width: 440px; }}
    .brand {{
      display: flex; align-items: center; gap: 10px;
      margin-bottom: 14px; font-weight: 700; font-size: 1.05rem;
    }}
    .pill {{
      background: #dbeafe; color: #1e40af; font-size: 0.72rem;
      padding: 3px 9px; border-radius: 999px; font-weight: 700; letter-spacing: 0.02em;
    }}
    .card {{
      background: var(--card); border: 1px solid var(--border);
      border-radius: 14px; padding: 28px;
      box-shadow: 0 10px 30px rgba(15, 23, 42, 0.06);
    }}
    h1 {{ margin: 0 0 6px; font-size: 1.35rem; }}
    .sub {{ margin: 0 0 18px; color: var(--muted); font-size: 0.9rem; line-height: 1.45; }}
    .err-box {{
      background: #fef2f2; border: 1px solid #fecaca; color: #991b1b;
      padding: 10px 12px; border-radius: 8px; margin-bottom: 14px; font-size: 0.88rem;
    }}
    label {{
      display: block; font-size: 0.83rem; font-weight: 600;
      margin: 12px 0 5px; color: var(--muted);
    }}
    .pw-wrap {{ position: relative; }}
    input {{
      width: 100%; padding: 10px 12px; border: 1px solid var(--border);
      border-radius: 8px; font: inherit; background: #fff;
    }}
    input:focus {{ outline: 2px solid #bfdbfe; border-color: var(--accent); }}
    .toggle-pw {{
      position: absolute; right: 8px; top: 50%; transform: translateY(-50%);
      background: transparent; border: 0; color: var(--muted); font-size: 0.78rem;
      font-weight: 600; cursor: pointer; padding: 4px 6px; width: auto; margin: 0;
    }}
    button.primary {{
      margin-top: 18px; width: 100%; padding: 11px; border: 0; border-radius: 8px;
      background: var(--accent); color: #fff; font-weight: 600; font-size: 0.95rem;
      cursor: pointer;
    }}
    button.primary:hover {{ background: var(--accent-dark); }}
    button.primary:disabled {{ opacity: 0.7; cursor: wait; }}
    .foot {{
      margin-top: 14px; font-size: 0.8rem; color: var(--muted); text-align: center;
    }}
  </style>
</head>
<body>
  <div class="shell">
    <div class="brand">
      <span>Acadmess</span>
      <span class="pill">FACULTY &amp; ADMIN PORTAL</span>
    </div>
    <div class="card">
      <h1>Acadmess Admin Login</h1>
      <p class="sub">
        Manage university courses, units, semester electives, document versions,
        and slide inspection.
      </p>
      {err_html}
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
      </form>
      <div class="foot">
        Students authenticate automatically when connecting Acadmess via ChatGPT OAuth.
      </div>
    </div>
  </div>
  <script>
    const pwInput = document.getElementById('password');
    const toggleBtn = document.getElementById('toggle-pw');
    toggleBtn.addEventListener('click', () => {{
      const showing = pwInput.type === 'text';
      pwInput.type = showing ? 'password' : 'text';
      toggleBtn.textContent = showing ? 'Show' : 'Hide';
    }});
    document.getElementById('login-form').addEventListener('submit', () => {{
      const btn = document.getElementById('submit-btn');
      btn.disabled = true;
      btn.textContent = 'Signing in...';
    }});
  </script>
</body>
</html>"""


@router.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(next: str = Query(default="/")) -> HTMLResponse:
    return HTMLResponse(content=_render_login_html(next_url=next))


@router.post("/admin/login", response_model=None)
def admin_login_submit(
    container: ContainerDep,
    email: Annotated[str, Form(...)],
    password: Annotated[str, Form(...)],
    next: Annotated[str, Form()] = "/",
) -> HTMLResponse | RedirectResponse:
    target = _safe_next_url(next)
    with container.session_provider() as session:
        user = container.user_service.authenticate(session, email=email, password=password)
        if user is None:
            return HTMLResponse(
                content=_render_login_html("Invalid email or password.", next_url=target),
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        if user.role != "admin":
            return HTMLResponse(
                content=_render_login_html(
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
    resp.set_cookie(
        key=ADMIN_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=(container.settings.env_mode == "production"),
        max_age=43200,
    )
    return resp


@router.get("/admin/logout")
@router.post("/admin/logout")
def admin_logout() -> RedirectResponse:
    resp = RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(ADMIN_COOKIE_NAME)
    return resp
