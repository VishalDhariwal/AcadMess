"""Student OAuth 2.1 login & testing-mode semester/elective selector routes."""

import html
import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import ContainerDep
from acadmess.auth.oauth_server import AcadmessOAuthProvider, decode_auth_tx
from acadmess.db.models import SemesterCourse

router = APIRouter(tags=["oauth-login"])


def _get_oauth_provider(request: Request) -> AcadmessOAuthProvider:
    return request.app.state.oauth_provider


def _load_offerings_catalog(container: ContainerDep) -> list[dict[str, object]]:
    with container.session_provider() as session:
        rows = list(
            session.scalars(
                select(SemesterCourse)
                .options(selectinload(SemesterCourse.subject))
                .order_by(
                    SemesterCourse.university,
                    SemesterCourse.program,
                    SemesterCourse.semester,
                )
            ).all()
        )
        return [
            {
                "university": o.university,
                "program": o.program,
                "semester": o.semester,
                "subject_id": str(o.subject_id),
                "code": o.subject.code,
                "name": o.subject.name,
                "is_elective": bool(o.is_elective),
                "elective_group": o.elective_group,
            }
            for o in rows
        ]


def _render_oauth_login_html(
    *,
    tx_token: str,
    allow_self_scope: bool,
    offerings: list[dict[str, object]],
    error: str | None = None,
) -> str:
    err_html = (
        f'<div style="background:#fef2f2;border:1px solid #fecaca;color:#991b1b;'
        f'padding:10px 12px;border-radius:6px;margin-bottom:14px;">{html.escape(error)}</div>'
        if error
        else ""
    )

    if allow_self_scope:
        universities = sorted({str(o["university"]) for o in offerings}) or ["Default"]
        programs = sorted({str(o["program"]) for o in offerings}) or ["B.Tech CSE"]
        uni_opts = "".join(
            f'<option value="{html.escape(u)}">{html.escape(u)}</option>' for u in universities
        )
        prog_opts = "".join(
            f'<option value="{html.escape(p)}">{html.escape(p)}</option>' for p in programs
        )
        sem_opts = "".join(f'<option value="{s}">Semester {s}</option>' for s in range(1, 9))
        catalog_json = json.dumps(offerings)
        scope_section = f"""
      <div style="background:#f8fafc;border:1px solid #dde2ec;
        border-radius:8px;padding:12px;margin-top:12px;">
        <div style="font-size:0.82rem;font-weight:700;color:#1e40af;margin-bottom:6px;">
          Testing Mode: Select Your Academic Scope
        </div>
        <label>Full Name (for new student sign-up)</label>
        <input type="text" name="full_name" placeholder="Student Name" />
        <label>University</label>
        <select name="university" id="uni-select">{uni_opts}</select>
        <label>Course / Program</label>
        <select name="program" id="prog-select">{prog_opts}</select>
        <label>Semester (1–8)</label>
        <select name="semester" id="sem-select">{sem_opts}</select>
        <div id="electives-box" style="margin-top:8px;"></div>
      </div>
      <script>
      const CATALOG = {catalog_json};
      function renderElectives() {{
        const u = document.getElementById('uni-select').value;
        const p = document.getElementById('prog-select').value;
        const s = Number(document.getElementById('sem-select').value);
        const box = document.getElementById('electives-box');
        const matches = CATALOG.filter(
          o => o.university === u && o.program === p && o.semester === s
        );
        const cores = matches.filter(o => !o.is_elective);
        const elecs = matches.filter(o => o.is_elective);
        let html = '<div style="font-size:0.8rem;color:#5a6578;margin-bottom:4px;">Core courses: ' +
          (cores.length ? cores.map(c => c.code).join(', ') : 'None assigned yet') + '</div>';
        if (elecs.length) {{
          html += '<div style="font-size:0.82rem;font-weight:600;' +
            'margin-top:6px;">Choose Electives:</div>';
          elecs.forEach(e => {{
            html += `<label style="display:flex;align-items:center;font-weight:400;">
              <input type="checkbox" name="elective_ids" value="${{e.subject_id}}"
                style="width:auto;margin-right:6px;" />
              ${{e.code}} — ${{e.name}}
            </label>`;
          }});
        }}
        box.innerHTML = html;
      }}
      ['uni-select', 'prog-select', 'sem-select'].forEach(id =>
        document.getElementById(id).addEventListener('change', renderElectives)
      );
      renderElectives();
      </script>"""
    else:
        scope_section = ""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Authorize Acadmess — Student Login</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #f6f7fb; color: #1b2432; margin: 0; display: grid; place-items: center;
      min-height: 100vh; padding: 20px; }}
    .card {{ width: 100%; max-width: 440px; background: #fff; border: 1px solid #dde2ec;
      border-radius: 10px; padding: 24px; }}
    label {{ display: block; font-size: 0.85rem; font-weight: 600; margin: 10px 0 4px;
      color: #5a6578; }}
    input, select {{ width: 100%; box-sizing: border-box; padding: 9px 10px;
      border: 1px solid #dde2ec; border-radius: 6px; font: inherit; background: #fff; }}
    button {{ margin-top: 16px; width: 100%; padding: 10px; border: 0; border-radius: 6px;
      background: #2563eb; color: #fff; font-weight: 600; cursor: pointer; }}
  </style>
</head>
<body>
  <div class="card">
    <h2 style="margin-top:0;">Connect ChatGPT to Acadmess</h2>
    <p style="color:#5a6578;font-size:0.9rem;">
      Sign in to grant ChatGPT read-only access to your authorized semester courses.
    </p>
    {err_html}
    <form method="post" action="/oauth/login">
      <input type="hidden" name="tx" value="{html.escape(tx_token)}" />
      <label>University Email</label>
      <input type="email" name="email" required placeholder="student@university.edu" />
      <label>Password</label>
      <input type="password" name="password" required minlength="6" />
      {scope_section}
      <button type="submit">Authorize Access</button>
    </form>
  </div>
</body>
</html>"""


@router.get("/oauth/login", response_class=HTMLResponse)
def oauth_login_page(
    request: Request,
    container: ContainerDep,
    tx: str = "",
) -> HTMLResponse:
    parsed = decode_auth_tx(tx, container.settings.session_secret)
    if parsed is None:
        return HTMLResponse(
            content=_render_oauth_login_html(
                tx_token="",
                allow_self_scope=False,
                offerings=[],
                error=(
                    "Invalid or expired OAuth session. "
                    "Please restart authorization from ChatGPT."
                ),
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    allow_self = (
        container.settings.allow_self_scope and container.settings.env_mode != "production"
    )
    offerings = _load_offerings_catalog(container) if allow_self else []
    return HTMLResponse(
        content=_render_oauth_login_html(
            tx_token=tx,
            allow_self_scope=allow_self,
            offerings=offerings,
        )
    )


@router.post("/oauth/login", response_model=None)
def oauth_login_submit(
    request: Request,
    container: ContainerDep,
    tx: Annotated[str, Form(...)],
    email: Annotated[str, Form(...)],
    password: Annotated[str, Form(...)],
    full_name: Annotated[str | None, Form()] = None,
    university: Annotated[str | None, Form()] = None,
    program: Annotated[str | None, Form()] = None,
    semester: Annotated[int | None, Form()] = None,
    elective_ids: Annotated[list[str] | None, Form()] = None,
) -> HTMLResponse | RedirectResponse:
    provider = _get_oauth_provider(request)
    allow_self = (
        container.settings.allow_self_scope and container.settings.env_mode != "production"
    )

    parsed_tx = decode_auth_tx(tx, container.settings.session_secret)
    if parsed_tx is None:
        return HTMLResponse(
            content=_render_oauth_login_html(
                tx_token="",
                allow_self_scope=False,
                offerings=[],
                error="Authorization request expired. Please retry from ChatGPT.",
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    offerings = _load_offerings_catalog(container) if allow_self else []

    with container.session_provider() as session:
        existing = container.user_service.get_by_email(session, email)
        if existing is None:
            if not allow_self:
                return HTMLResponse(
                    content=_render_oauth_login_html(
                        tx_token=tx,
                        allow_self_scope=False,
                        offerings=[],
                        error="Invalid email or password.",
                    ),
                    status_code=status.HTTP_401_UNAUTHORIZED,
                )
            try:
                user = container.user_service.create_user(
                    session,
                    email=email,
                    password=password,
                    full_name=(full_name or email.split("@")[0]).strip(),
                    role="student",
                    university=university or "Default",
                    program=program or "B.Tech CSE",
                    current_semester=semester or 1,
                )
            except ValueError as exc:
                return HTMLResponse(
                    content=_render_oauth_login_html(
                        tx_token=tx,
                        allow_self_scope=allow_self,
                        offerings=offerings,
                        error=str(exc),
                    ),
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
        else:
            user = container.user_service.authenticate(session, email=email, password=password)
            if user is None:
                return HTMLResponse(
                    content=_render_oauth_login_html(
                        tx_token=tx,
                        allow_self_scope=allow_self,
                        offerings=offerings,
                        error="Invalid email or password.",
                    ),
                    status_code=status.HTTP_401_UNAUTHORIZED,
                )

        if (
            allow_self
            and university
            and program
            and semester is not None
            and user.role == "student"
        ):
            parsed_electives = [uuid.UUID(e) for e in (elective_ids or []) if e]
            container.user_service.sync_testing_enrollments(
                session,
                user=user,
                university=university,
                program=program,
                semester=semester,
                elective_subject_ids=parsed_electives,
            )

        redirect_url = provider.complete_login_authorization(
            session, tx_token=tx, user_id=user.id
        )

    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)
