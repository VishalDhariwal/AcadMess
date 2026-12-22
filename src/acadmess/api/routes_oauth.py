"""OAuth 2.1 local pairing and token revocation routes."""

# Inline authorization templates intentionally keep their markup readable.
# ruff: noqa: E501

import html
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select

from acadmess.api.deps import ContainerDep, PortalApiDep
from acadmess.api.rate_limits import enforce_account_limit
from acadmess.auth.oauth_server import AcadmessOAuthProvider, decode_auth_tx
from acadmess.db.models import OAuthClient, OAuthToken, Workspace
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


@router.get("/oauth/login", response_class=HTMLResponse)
def oauth_login_page(
    request: Request,
    container: ContainerDep,
    tx: str = "",
) -> HTMLResponse:
    parsed = decode_auth_tx(tx, container.settings.session_secret)
    if parsed is None:
        return HTMLResponse(
            content=_render_local_pairing_html(
                tx_token="",
                error="This authorization request expired. Reconnect from ChatGPT, then use a fresh local pairing code.",
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    client_name = _local_oauth_client_name(container, parsed.client_id)
    return HTMLResponse(
        content=_render_local_pairing_html(tx_token=tx, client_name=client_name)
    )


@router.post("/oauth/login", response_model=None)
def oauth_login_submit(
    request: Request,
    container: ContainerDep,
    tx: Annotated[str, Form(...)],
    pairing_code: Annotated[str | None, Form()] = None,
) -> HTMLResponse | RedirectResponse:
    provider = _get_oauth_provider(request)
    parsed_tx = decode_auth_tx(tx, container.settings.session_secret)
    if parsed_tx is None:
        return HTMLResponse(
            content=_render_local_pairing_html(
                tx_token="",
                error="This authorization request expired. Reconnect from ChatGPT and try again.",
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )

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
