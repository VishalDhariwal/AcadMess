"""OAuth 2.1 Authorization Server provider with DCR and PKCE backed by PostgreSQL."""

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime, timedelta

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from acadmess.auth.passwords import hash_token
from acadmess.config import Settings
from acadmess.db.models import OAuthClient, OAuthCode, User
from acadmess.db.models import OAuthToken as OAuthTokenRow


class PendingAuthTx(BaseModel):
    """Signed short-lived pending OAuth authorization request."""

    client_id: str
    redirect_uri: str
    redirect_uri_provided_explicitly: bool
    code_challenge: str
    state: str | None = None
    scopes: list[str]
    resource: str | None = None
    exp: int


class PendingConsentTx(BaseModel):
    """Signed short-lived consent token binding an authenticated user to a pending OAuth tx."""

    tx_token: str
    user_id: str
    exp: int


def _sign_tx(payload_b64: str, secret: str) -> str:
    mac = hmac.new(
        secret.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(mac).decode("ascii").rstrip("=")


def encode_auth_tx(tx: PendingAuthTx, secret: str) -> str:
    """Serialize and HMAC-sign a pending authorization transaction."""
    raw = tx.model_dump_json().encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"{payload_b64}.{_sign_tx(payload_b64, secret)}"


def decode_auth_tx(token: str, secret: str) -> PendingAuthTx | None:
    """Verify signature and expiry of a pending authorization transaction."""
    try:
        payload_b64, sig = token.split(".", 1)
        if not hmac.compare_digest(sig, _sign_tx(payload_b64, secret)):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        tx = PendingAuthTx.model_validate_json(raw)
        if tx.exp < int(time.time()):
            return None
        return tx
    except Exception:
        return None


def encode_consent_tx(consent: PendingConsentTx, secret: str) -> str:
    """Serialize and HMAC-sign a pending multi-workspace consent step."""
    raw = consent.model_dump_json().encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"{payload_b64}.{_sign_tx(payload_b64, secret)}"


def decode_consent_tx(token: str, secret: str) -> PendingConsentTx | None:
    """Verify signature and expiry of a pending workspace consent token."""
    try:
        payload_b64, sig = token.split(".", 1)
        if not hmac.compare_digest(sig, _sign_tx(payload_b64, secret)):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        consent = PendingConsentTx.model_validate_json(raw)
        if consent.exp < int(time.time()):
            return None
        return consent
    except Exception:
        return None


class AcadmessOAuthProvider(
    OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]
):
    """Handles DCR, PKCE authorization codes, and hashed OAuth 2.1 tokens."""

    def __init__(
        self,
        *,
        session_provider: Callable[[], AbstractContextManager[Session]],
        settings: Settings,
    ) -> None:
        self.session_provider = session_provider
        self.settings = settings

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        with self.session_provider() as session:
            row = session.scalar(
                select(OAuthClient).where(OAuthClient.client_id == client_id)
            )
            if row is None:
                return None
            return OAuthClientInformationFull.model_validate(row.client_info_json)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        if not client_info.client_id:
            client_info.client_id = f"acadmess_{secrets.token_urlsafe(16)}"
        secret_hash = (
            hash_token(client_info.client_secret) if client_info.client_secret else None
        )
        with self.session_provider() as session:
            existing = session.scalar(
                select(OAuthClient).where(OAuthClient.client_id == client_info.client_id)
            )
            if existing is not None:
                existing.client_secret_hash = secret_hash
                existing.client_info_json = client_info.model_dump(mode="json")
            else:
                session.add(
                    OAuthClient(
                        client_id=client_info.client_id,
                        client_secret_hash=secret_hash,
                        client_info_json=client_info.model_dump(mode="json"),
                    )
                )
            session.flush()

    async def authorize(
        self,
        client: OAuthClientInformationFull,
        params: AuthorizationParams,
    ) -> str:
        tx = PendingAuthTx(
            client_id=client.client_id or "",
            redirect_uri=str(params.redirect_uri),
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            code_challenge=params.code_challenge,
            state=params.state,
            scopes=list(params.scopes or []),
            resource=str(params.resource) if params.resource else None,
            exp=int(time.time()) + 600,
        )
        signed = encode_auth_tx(tx, self.settings.session_secret)
        return f"/oauth/login?tx={signed}"

    def complete_login_authorization(
        self,
        session: Session,
        *,
        tx_token: str,
        user_id: uuid.UUID,
        authorized_workspace_ids: list[uuid.UUID] | None = None,
    ) -> str:
        """Issue a single-use PKCE authorization code after login and workspace consent."""
        tx = decode_auth_tx(tx_token, self.settings.session_secret)
        if tx is None:
            raise ValueError("Authorization session expired or invalid. Please retry from ChatGPT.")

        raw_code = secrets.token_urlsafe(32)
        expires_at = datetime.now(UTC) + timedelta(minutes=5)
        ws_ids = [str(w) for w in (authorized_workspace_ids or [])]
        session.add(
            OAuthCode(
                code=raw_code,
                client_id=tx.client_id,
                user_id=user_id,
                code_challenge=tx.code_challenge,
                redirect_uri=tx.redirect_uri,
                scopes_json={
                    "scopes": tx.scopes,
                    "redirect_explicit": tx.redirect_uri_provided_explicitly,
                },
                authorized_workspace_ids_json=ws_ids,
                resource=tx.resource,
                expires_at=expires_at,
                used=False,
            )
        )
        session.flush()
        return construct_redirect_uri(tx.redirect_uri, code=raw_code, state=tx.state)

    async def load_authorization_code(
        self,
        client: OAuthClientInformationFull,
        authorization_code: str,
    ) -> AuthorizationCode | None:
        with self.session_provider() as session:
            row = session.scalar(
                select(OAuthCode).where(
                    OAuthCode.code == authorization_code,
                    OAuthCode.client_id == client.client_id,
                    OAuthCode.used.is_(False),
                )
            )
            if row is None:
                return None

            scopes_meta = row.scopes_json
            if isinstance(scopes_meta, dict):
                scopes = list(scopes_meta.get("scopes") or [])
                redirect_explicit = bool(scopes_meta.get("redirect_explicit", True))
            else:
                scopes = list(scopes_meta or [])
                redirect_explicit = True

            exp_dt = row.expires_at
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=UTC)

            return AuthorizationCode(
                code=row.code,
                scopes=scopes,
                expires_at=exp_dt.timestamp(),
                client_id=row.client_id,
                code_challenge=row.code_challenge,
                redirect_uri=row.redirect_uri,  # type: ignore[arg-type]
                redirect_uri_provided_explicitly=redirect_explicit,
                resource=row.resource,
                subject=str(row.user_id),
            )

    async def exchange_authorization_code(
        self,
        client: OAuthClientInformationFull,
        authorization_code: AuthorizationCode,
    ) -> OAuthToken:
        ttl = self.settings.oauth_access_token_ttl_seconds
        raw_access = secrets.token_urlsafe(40)
        raw_refresh = secrets.token_urlsafe(40)
        expires_at = datetime.now(UTC) + timedelta(seconds=ttl)

        with self.session_provider() as session:
            code_row = session.scalar(
                select(OAuthCode).where(
                    OAuthCode.code == authorization_code.code,
                    OAuthCode.client_id == client.client_id,
                )
            )
            if code_row is None or code_row.used:
                raise ValueError("Authorization code is invalid or already used.")
            code_row.used = True

            user_id = uuid.UUID(authorization_code.subject)
            ws_ids = list(getattr(code_row, "authorized_workspace_ids_json", None) or [])
            session.add(
                OAuthTokenRow(
                    token_hash=hash_token(raw_access),
                    refresh_token_hash=hash_token(raw_refresh),
                    client_id=client.client_id or "",
                    user_id=user_id,
                    scopes_json=list(authorization_code.scopes),
                    authorized_workspace_ids_json=ws_ids,
                    resource=authorization_code.resource,
                    expires_at=expires_at,
                    revoked=False,
                )
            )
            session.flush()

        scope_str = " ".join(authorization_code.scopes) if authorization_code.scopes else None
        return OAuthToken(
            access_token=raw_access,
            token_type="Bearer",
            expires_in=ttl,
            scope=scope_str,
            refresh_token=raw_refresh,
        )

    async def load_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: str,
    ) -> RefreshToken | None:
        r_hash = hash_token(refresh_token)
        with self.session_provider() as session:
            row = session.scalar(
                select(OAuthTokenRow).where(
                    OAuthTokenRow.refresh_token_hash == r_hash,
                    OAuthTokenRow.client_id == client.client_id,
                    OAuthTokenRow.revoked.is_(False),
                )
            )
            if row is None:
                return None
            return RefreshToken(
                token=refresh_token,
                client_id=row.client_id,
                scopes=list(row.scopes_json or []),
                expires_at=None,
                resource=row.resource,
                subject=str(row.user_id),
            )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        ttl = self.settings.oauth_access_token_ttl_seconds
        raw_access = secrets.token_urlsafe(40)
        raw_refresh = secrets.token_urlsafe(40)
        expires_at = datetime.now(UTC) + timedelta(seconds=ttl)
        old_hash = hash_token(refresh_token.token)

        with self.session_provider() as session:
            old_row = session.scalar(
                select(OAuthTokenRow).where(
                    OAuthTokenRow.refresh_token_hash == old_hash,
                    OAuthTokenRow.client_id == client.client_id,
                )
            )
            if old_row is None or old_row.revoked:
                raise ValueError("Refresh token is invalid or revoked.")
            old_row.revoked = True

            next_scopes = scopes or list(old_row.scopes_json or [])
            ws_ids = list(getattr(old_row, "authorized_workspace_ids_json", None) or [])
            session.add(
                OAuthTokenRow(
                    token_hash=hash_token(raw_access),
                    refresh_token_hash=hash_token(raw_refresh),
                    client_id=client.client_id or "",
                    user_id=old_row.user_id,
                    scopes_json=next_scopes,
                    authorized_workspace_ids_json=ws_ids,
                    resource=old_row.resource,
                    expires_at=expires_at,
                    revoked=False,
                )
            )
            session.flush()

        return OAuthToken(
            access_token=raw_access,
            token_type="Bearer",
            expires_in=ttl,
            scope=" ".join(next_scopes) if next_scopes else None,
            refresh_token=raw_refresh,
        )

    async def load_access_token(self, token: str) -> AccessToken | None:
        t_hash = hash_token(token)
        now = datetime.now(UTC)
        with self.session_provider() as session:
            row = session.scalar(
                select(OAuthTokenRow).where(
                    OAuthTokenRow.token_hash == t_hash,
                    OAuthTokenRow.revoked.is_(False),
                )
            )
            if row is None:
                return None

            exp_dt = row.expires_at
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=UTC)
            if exp_dt <= now:
                return None

            user = session.scalar(select(User).where(User.id == row.user_id))
            if user is None or not user.is_active:
                return None

            ws_ids = list(getattr(row, "authorized_workspace_ids_json", None) or [])
            return AccessToken(
                token=token,
                client_id=row.client_id,
                scopes=list(row.scopes_json or []),
                expires_at=int(exp_dt.timestamp()),
                resource=row.resource,
                subject=str(user.id),
                claims={
                    "role": user.role,
                    "university": user.university,
                    "program": user.program,
                    "semester": user.current_semester,
                    "workspace_ids": ws_ids,
                },
            )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        h = hash_token(token.token)
        with self.session_provider() as session:
            rows = list(
                session.scalars(
                    select(OAuthTokenRow).where(
                        (OAuthTokenRow.token_hash == h)
                        | (OAuthTokenRow.refresh_token_hash == h)
                    )
                ).all()
            )
            for row in rows:
                row.revoked = True
            session.flush()


def json_safe_token_claims(access_token: AccessToken) -> str:
    """Return compact debug string for token claims without exposing raw token."""
    return json.dumps({"subject": access_token.subject, "claims": access_token.claims})
