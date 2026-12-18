"""OAuth 2.1 login, testing-mode scope picker, and multi-workspace consent routes."""

# Inline authorization templates intentionally keep their markup readable.
# ruff: noqa: E501

import html
import time
import uuid
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from acadmess.api.deps import ContainerDep, PortalApiDep
from acadmess.api.rate_limits import enforce_account_limit
from acadmess.api.ui.icons import brand_logo_data_uri, icon_brand_logo
from acadmess.api.ui.security import json_for_html_script
from acadmess.auth.oauth_server import (
    AcadmessOAuthProvider,
    PendingConsentTx,
    decode_auth_tx,
    decode_consent_tx,
    encode_consent_tx,
)
from acadmess.db.models import (
    OAuthClient,
    OAuthToken,
    SemesterCourse,
    Workspace,
    WorkspaceMembership,
)
from acadmess.local_mode import consume_local_mcp_pairing_code

router = APIRouter(tags=["oauth-login"])


@router.post("/api/oauth/connections/{client_id}/revoke")
def revoke_oauth_connection(client_id: str, ctx: PortalApiDep) -> dict[str, int]:
    """Revoke every active token for one OAuth client owned by the signed-in user."""
    if ctx.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required."
        )
    with ctx.container.session_provider() as session:
        tokens = list(
            session.scalars(
                select(OAuthToken).where(
                    OAuthToken.client_id == client_id,
                    OAuthToken.user_id == ctx.user.id,
                    OAuthToken.revoked.is_(False),
                )
            ).all()
        )
        if not tokens:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Active connection not found."
            )
        for token in tokens:
            token.revoked = True
        session.flush()
    return {"revoked": len(tokens)}


def _get_oauth_provider(request: Request) -> AcadmessOAuthProvider:
    return request.app.state.oauth_provider


def _local_oauth_client_name(container: ContainerDep, client_id: str) -> str:
    with container.session_provider() as session:
        client = session.scalar(select(OAuthClient).where(OAuthClient.client_id == client_id))
        if client is None:
            return "External MCP client"
        info = client.client_info_json or {}
        return str(info.get("client_name") or "External MCP client")


def _render_local_pairing_html(
    *, tx_token: str, client_name: str = "External MCP client", error: str | None = None
) -> str:
    error_html = (
        f'<p role="alert" style="padding:10px;border-radius:8px;background:#fff1f2;color:#be123c;">{html.escape(error)}</p>'
        if error
        else ""
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" /><title>Authorize local Acadmess</title>
<style>*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;place-items:center;padding:20px;background:#f7f8fc;color:#111827;font:16px/1.5 system-ui,sans-serif}}main{{width:min(100%,440px);padding:28px;border:1px solid #e2e8f0;border-radius:16px;background:white}}h1{{margin-top:0;font-size:1.55rem}}p{{color:#64748b}}label{{display:block;margin:18px 0 6px;font-weight:650}}input{{width:100%;padding:11px;border:1px solid #cbd5e1;border-radius:8px;font:inherit}}button{{width:100%;margin-top:16px;padding:12px;border:0;border-radius:8px;background:#2563eb;color:white;font:inherit;font-weight:700}}</style></head>
<body><main><h1>Authorize your local library</h1><p>Requesting client: <strong>{html.escape(client_name)}</strong>.</p><p>Enter the one-time approval code shown in your local Acadmess Integrations page. This approves only your Personal workspace for this client. No Acadmess account or password is used.</p>
{error_html}<form method="post" action="/oauth/login"><input type="hidden" name="tx" value="{html.escape(tx_token, quote=True)}" />
<label for="pairing_code">One-time local approval code</label><input id="pairing_code" name="pairing_code" autocomplete="one-time-code" maxlength="64" required />
<button type="submit">Authorize local workspace</button></form></main></body></html>"""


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
        catalog_json = json_for_html_script(offerings)
        scope_section = f"""
      <details style="background:#f8fafc;border:1px solid #dde2ec;
        border-radius:8px;padding:10px 12px;margin-top:12px;">
        <summary style="font-size:0.82rem;font-weight:700;color:#1e40af;cursor:pointer;">
          Testing Mode: Select Your Academic Scope (New University Student Only)
        </summary>
        <div style="font-size:0.78rem;color:#5a6578;margin:6px 0 8px;">
          Personal Workspace users and already-enrolled accounts can leave this closed and just
          sign in above.
        </div>
        <label style="display:flex;align-items:center;font-weight:600;margin:6px 0;">
          <input type="checkbox" name="override_scope" value="true"
            style="width:auto;margin-right:6px;" />
          Apply this semester scope on sign-in / sign-up
        </label>
        <label>Full Name (for new student sign-up)</label>
        <input type="text" name="full_name" placeholder="Student Name" />
        <label>University</label>
        <select name="university" id="uni-select">{uni_opts}</select>
        <label>Course / Program</label>
        <select name="program" id="prog-select">{prog_opts}</select>
        <label>Semester (1–8)</label>
        <select name="semester" id="sem-select">{sem_opts}</select>
        <div id="electives-box" style="margin-top:8px;"></div>
      </details>
      <script type="application/json" id="oauth-catalog">{catalog_json}</script>
      <script>
      const CATALOG = JSON.parse(document.getElementById('oauth-catalog').textContent);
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
        const coreLine = document.createElement('div');
        coreLine.style.cssText = 'font-size:0.8rem;color:#5a6578;margin-bottom:4px;';
        coreLine.append(document.createTextNode('Core courses: '));
        coreLine.append(document.createTextNode(
          cores.length ? cores.map(c => c.code).join(', ') : 'None assigned yet'
        ));
        const fragment = document.createDocumentFragment();
        fragment.append(coreLine);
        if (elecs.length) {{
          const heading = document.createElement('div');
          heading.style.cssText = 'font-size:0.82rem;font-weight:600;margin-top:6px;';
          heading.textContent = 'Choose Electives:';
          fragment.append(heading);
          elecs.forEach(e => {{
            const label = document.createElement('label');
            label.style.cssText = 'display:flex;align-items:center;font-weight:400;';
            const checkbox = document.createElement('input');
            checkbox.type = 'checkbox';
            checkbox.name = 'elective_ids';
            checkbox.value = String(e.subject_id || '');
            checkbox.style.cssText = 'width:auto;margin-right:6px;';
            label.append(checkbox, document.createTextNode(
              String(e.code || '') + ' — ' + String(e.name || '')
            ));
            fragment.append(label);
          }});
        }}
        box.replaceChildren(fragment);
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
  <link rel="icon" type="image/png" href="{brand_logo_data_uri()}" />
  <title>Authorize Acadmess — Connect LLM</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: #f9fafb; color: #111827; margin: 0; display: grid; place-items: center;
      min-height: 100vh; padding: 20px; -webkit-font-smoothing: antialiased;
    }}
    .wrap {{ width: 100%; max-width: 452px; }}
    .brand {{
      display: flex; align-items: center; gap: 10px; margin-bottom: 14px;
      font-weight: 700; font-size: 1.08rem;
    }}
    .brand-mark {{
      width: 36px; height: 36px; border-radius: 9px; padding: 3px;
      background: #ffffff; border: 1px solid #e5e7eb; display: grid; place-items: center;
    }}
    .card {{
      background: #fff; border: 1px solid #e5e7eb;
      border-radius: 12px; padding: 24px; box-shadow: 0 1px 3px rgba(17, 24, 39, 0.05);
    }}
    label {{ display: block; font-size: 0.82rem; font-weight: 600; margin: 10px 0 4px;
      color: #4b5563; }}
    input, select {{ width: 100%; box-sizing: border-box; padding: 9px 11px;
      border: 1px solid #e5e7eb; border-radius: 8px; font: inherit; background: #fff; }}
    input:focus, select:focus {{ outline: 2px solid #bfdbfe; border-color: #2563eb; }}
    button {{ margin-top: 16px; width: 100%; padding: 10px; border: 0; border-radius: 8px;
      background: #2563eb; color: #fff; font-weight: 600; cursor: pointer; }}
    button:hover {{ background: #1d4ed8; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="brand">
      <span class="brand-mark">{icon_brand_logo(26)}</span><span>Acadmess</span>
    </div>
    <div class="card">
      <h2 style="margin-top:0;font-size:1.25rem;letter-spacing:-0.01em;">
        Connect External AI to Acadmess
      </h2>
      <p style="color:#6b7280;font-size:0.89rem;">
        Sign in to grant ChatGPT or Claude read-only MCP access to your authorized workspaces.
      </p>
      {err_html}
      <form method="post" action="/oauth/login">
        <input type="hidden" name="tx" value="{html.escape(tx_token)}" />
        <label>Email</label>
        <input type="email" name="email" required placeholder="learner@university.edu" />
        <label>Password</label>
        <input type="password" name="password" required minlength="6" />
        {scope_section}
        <button type="submit">Continue</button>
      </form>
    </div>
  </div>
</body>
</html>"""


def _render_workspace_consent_html(
    *,
    tx_token: str,
    consent_token: str,
    user_email: str,
    workspaces: list[tuple[Workspace, WorkspaceMembership]],
    error: str | None = None,
) -> str:
    err_html = (
        f'<div style="background:#fef2f2;border:1px solid #fecaca;color:#991b1b;'
        f'padding:10px 12px;border-radius:6px;margin-bottom:14px;">{html.escape(error)}</div>'
        if error
        else ""
    )
    items = ""
    for ws, mem in workspaces:
        scope_detail = (
            f" ({mem.program or 'All programs'} · Sem {mem.current_semester})"
            if ws.kind == "university" and mem.role == "student" and mem.current_semester
            else ""
        )
        items += f"""
        <label style="display:flex;align-items:flex-start;gap:10px;padding:10px;
          border:1px solid #dde2ec;border-radius:8px;margin-top:8px;cursor:pointer;">
          <input type="checkbox" name="workspace_ids" value="{ws.id}" checked
            style="width:auto;margin-top:3px;" />
          <span>
            <strong>{html.escape(ws.name)}</strong><br />
            <span style="font-size:0.8rem;color:#5a6578;">
              {html.escape(ws.kind.title())} · Role:
              {html.escape(mem.role)}{html.escape(scope_detail)}
            </span>
          </span>
        </label>"""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <link rel="icon" type="image/png" href="{brand_logo_data_uri()}" />
  <title>Choose Workspaces — Acadmess OAuth</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: #f9fafb; color: #111827; margin: 0; display: grid; place-items: center;
      min-height: 100vh; padding: 20px; -webkit-font-smoothing: antialiased;
    }}
    .wrap {{ width: 100%; max-width: 480px; }}
    .brand {{
      display: flex; align-items: center; gap: 10px; margin-bottom: 14px;
      font-weight: 700; font-size: 1.08rem;
    }}
    .brand-mark {{
      width: 36px; height: 36px; border-radius: 9px; padding: 3px;
      background: #ffffff; border: 1px solid #e5e7eb; display: grid; place-items: center;
    }}
    .card {{
      background: #fff; border: 1px solid #e5e7eb;
      border-radius: 12px; padding: 24px; box-shadow: 0 1px 3px rgba(17, 24, 39, 0.05);
    }}
    button {{ margin-top: 16px; width: 100%; padding: 10px; border: 0; border-radius: 8px;
      background: #2563eb; color: #fff; font-weight: 600; cursor: pointer; }}
    button:hover {{ background: #1d4ed8; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="brand">
      <span class="brand-mark">{icon_brand_logo(26)}</span><span>Acadmess</span>
    </div>
    <div class="card">
      <h2 style="margin-top:0;font-size:1.25rem;letter-spacing:-0.01em;">
        Choose Workspaces to Share
      </h2>
      <p style="color:#6b7280;font-size:0.89rem;">
        Signed in as <strong>{html.escape(user_email)}</strong>. Select which workspaces this LLM
        connection can read:
      </p>
      {err_html}
      <form method="post" action="/oauth/login">
        <input type="hidden" name="tx" value="{html.escape(tx_token)}" />
        <input type="hidden" name="consent_token" value="{html.escape(consent_token)}" />
        {items}
        <button type="submit">Authorize Selected Workspaces</button>
      </form>
    </div>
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
        if container.settings.deployment_mode == "local":
            return HTMLResponse(
                content=_render_local_pairing_html(
                    tx_token="",
                    error="This authorization request expired. Reconnect from ChatGPT, then use a fresh local pairing code.",
                ),
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return HTMLResponse(
            content=_render_oauth_login_html(
                tx_token="",
                allow_self_scope=False,
                offerings=[],
                error=(
                    "Invalid or expired OAuth session. "
                    "Please restart authorization from ChatGPT or Claude."
                ),
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if container.settings.deployment_mode == "local":
        client_name = _local_oauth_client_name(container, parsed.client_id)
        return HTMLResponse(
            content=_render_local_pairing_html(tx_token=tx, client_name=client_name)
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
    pairing_code: Annotated[str | None, Form()] = None,
    email: Annotated[str | None, Form()] = None,
    password: Annotated[str | None, Form()] = None,
    full_name: Annotated[str | None, Form()] = None,
    university: Annotated[str | None, Form()] = None,
    program: Annotated[str | None, Form()] = None,
    semester: Annotated[int | None, Form()] = None,
    elective_ids: Annotated[list[str] | None, Form()] = None,
    override_scope: Annotated[str | None, Form()] = None,
    consent_token: Annotated[str | None, Form()] = None,
    workspace_ids: Annotated[list[str] | None, Form()] = None,
) -> HTMLResponse | RedirectResponse:
    provider = _get_oauth_provider(request)
    allow_self = (
        container.settings.allow_self_scope and container.settings.env_mode != "production"
    )

    parsed_tx = decode_auth_tx(tx, container.settings.session_secret)
    if parsed_tx is None:
        if container.settings.deployment_mode == "local":
            return HTMLResponse(
                content=_render_local_pairing_html(
                    tx_token="",
                    error="This authorization request expired. Reconnect from ChatGPT and try again.",
                ),
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return HTMLResponse(
            content=_render_oauth_login_html(
                tx_token="",
                allow_self_scope=False,
                offerings=[],
                error="Authorization request expired. Please retry from ChatGPT or Claude.",
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if container.settings.deployment_mode == "local":
        client_host = request.client.host if request.client else "unknown"
        enforce_account_limit(request, "auth", f"local-mcp-pair:{client_host}")
        client_name = _local_oauth_client_name(container, parsed_tx.client_id)
        paired = consume_local_mcp_pairing_code(request.app, pairing_code or "")
        if paired is None:
            return HTMLResponse(
                content=_render_local_pairing_html(
                    tx_token=tx,
                    client_name=client_name,
                    error="That code is invalid, expired, or already used. Return to local Integrations and generate a fresh code.",
                ),
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        user_id, workspace_id = paired
        with container.session_provider() as session:
            user = container.user_service.get_by_id(session, user_id)
            workspace = session.scalar(select(Workspace).where(Workspace.id == workspace_id))
            if (
                user is None
                or workspace is None
                or workspace.kind != "personal"
                or workspace.owner_user_id != user_id
                or not workspace.is_active
            ):
                return HTMLResponse(
                    content=_render_local_pairing_html(
                        tx_token=tx,
                        client_name=client_name,
                        error="The local workspace is unavailable. Return to Acadmess and try again.",
                    ),
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            redirect_url = provider.complete_login_authorization(
                session,
                tx_token=tx,
                user_id=user_id,
                authorized_workspace_ids=[workspace_id],
            )
        return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)

    # Step 2: Handle multi-workspace consent submission
    if consent_token:
        consent = decode_consent_tx(consent_token, container.settings.session_secret)
        if consent is None or consent.tx_token != tx:
            return HTMLResponse(
                content=_render_oauth_login_html(
                    tx_token=tx,
                    allow_self_scope=allow_self,
                    offerings=_load_offerings_catalog(container) if allow_self else [],
                    error="Consent session expired. Please sign in again.",
                ),
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        user_uuid = uuid.UUID(consent.user_id)
        with container.session_provider() as session:
            user = container.user_service.get_by_id(session, user_uuid)
            user_ws = container.workspace_service.list_user_workspaces(session, user_uuid)
            allowed_ids = {ws.id for ws, _mem in user_ws}
            selected_ids = [
                uuid.UUID(raw)
                for raw in (workspace_ids or [])
                if raw and uuid.UUID(raw) in allowed_ids
            ]
            if not selected_ids:
                return HTMLResponse(
                    content=_render_workspace_consent_html(
                        tx_token=tx,
                        consent_token=consent_token,
                        user_email=user.email if user else "",
                        workspaces=user_ws,
                        error="Select at least one workspace to authorize.",
                    ),
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            redirect_url = provider.complete_login_authorization(
                session,
                tx_token=tx,
                user_id=user_uuid,
                authorized_workspace_ids=selected_ids,
            )
        return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)

    offerings = _load_offerings_catalog(container) if allow_self else []
    if not email or not password:
        return HTMLResponse(
            content=_render_oauth_login_html(
                tx_token=tx,
                allow_self_scope=allow_self,
                offerings=offerings,
                error="Email and password are required.",
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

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
            and (existing is None or override_scope == "true")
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

        user_ws = container.workspace_service.list_user_workspaces(session, user.id)
        if len(user_ws) > 1:
            c_token = encode_consent_tx(
                PendingConsentTx(
                    tx_token=tx,
                    user_id=str(user.id),
                    exp=int(time.time()) + 300,
                ),
                container.settings.session_secret,
            )
            return HTMLResponse(
                content=_render_workspace_consent_html(
                    tx_token=tx,
                    consent_token=c_token,
                    user_email=user.email,
                    workspaces=user_ws,
                )
            )

        authorized_ws = [user_ws[0][0].id] if len(user_ws) == 1 else None
        redirect_url = provider.complete_login_authorization(
            session,
            tx_token=tx,
            user_id=user.id,
            authorized_workspace_ids=authorized_ws,
        )

    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)
