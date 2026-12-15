"""Admin authentication routes (/admin/login, /admin/logout)."""

import html
from typing import Annotated

from fastapi import APIRouter, Form, status
from fastapi.responses import HTMLResponse, RedirectResponse

from acadmess.api.deps import ContainerDep
from acadmess.auth.admin_sessions import ADMIN_COOKIE_NAME, create_admin_session_token

router = APIRouter(tags=["admin-auth"])


def _render_login_html(error: str | None = None) -> str:
    err_html = (
        f'<div style="background:#fef2f2;border:1px solid #fecaca;color:#991b1b;'
        f'padding:10px 12px;border-radius:6px;margin-bottom:14px;">{html.escape(error)}</div>'
        if error
        else ""
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Admin Login — Acadmess</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #f6f7fb; color: #1b2432; margin: 0; display: grid; place-items: center;
      min-height: 100vh; }}
    .card {{ width: 100%; max-width: 400px; background: #fff; border: 1px solid #dde2ec;
      border-radius: 10px; padding: 24px; }}
    label {{ display: block; font-size: 0.85rem; font-weight: 600; margin: 10px 0 4px;
      color: #5a6578; }}
    input {{ width: 100%; box-sizing: border-box; padding: 9px 10px; border: 1px solid #dde2ec;
      border-radius: 6px; font: inherit; }}
    button {{ margin-top: 16px; width: 100%; padding: 10px; border: 0; border-radius: 6px;
      background: #2563eb; color: #fff; font-weight: 600; cursor: pointer; }}
  </style>
</head>
<body>
  <div class="card">
    <h2 style="margin-top:0;">Acadmess Admin Login</h2>
    <p style="color:#5a6578;font-size:0.9rem;">
      Sign in with an administrator account to manage courses, curriculum, and documents.
    </p>
    {err_html}
    <form method="post" action="/admin/login">
      <label>Email</label>
      <input type="email" name="email" required placeholder="admin@university.edu" />
      <label>Password</label>
      <input type="password" name="password" required />
      <button type="submit">Sign In</button>
    </form>
  </div>
</body>
</html>"""


@router.get("/admin/login", response_class=HTMLResponse)
def admin_login_page() -> HTMLResponse:
    return HTMLResponse(content=_render_login_html())


@router.post("/admin/login", response_model=None)
def admin_login_submit(
    container: ContainerDep,
    email: Annotated[str, Form(...)],
    password: Annotated[str, Form(...)],
) -> HTMLResponse | RedirectResponse:
    with container.session_provider() as session:
        user = container.user_service.authenticate(session, email=email, password=password)
        if user is None:
            return HTMLResponse(
                content=_render_login_html("Invalid email or password."),
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        if user.role != "admin":
            return HTMLResponse(
                content=_render_login_html("Admin privileges required to access the dashboard."),
                status_code=status.HTTP_403_FORBIDDEN,
            )
        token = create_admin_session_token(
            user_id=user.id,
            role=user.role,
            secret=container.settings.session_secret,
        )

    resp = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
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
