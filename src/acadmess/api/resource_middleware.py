"""Request-size and shared rate-limit middleware for resource-sensitive routes."""

import ipaddress
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from starlette.concurrency import run_in_threadpool

from acadmess.api.rate_limits import consume_rate_limit

logger = logging.getLogger(__name__)
ASGIApp = Callable[
    [dict[str, Any], Callable[..., Awaitable[Any]], Callable[..., Awaitable[None]]], Awaitable[None]
]


async def _json_response(send, status_code: int, detail: str, *, retry_after: int | None = None):
    body = json.dumps({"detail": detail}).encode("utf-8")
    headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    if retry_after is not None:
        headers.append((b"retry-after", str(retry_after).encode("ascii")))
    await send({"type": "http.response.start", "status": status_code, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class UploadRequestSizeLimitMiddleware:
    """Reject upload request bodies by declared and streamed size before endpoint work."""

    def __init__(self, app: ASGIApp, *, max_request_bytes: int) -> None:
        self.app = app
        self.max_request_bytes = max_request_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return

        content_length = next(
            (
                value
                for name, value in scope.get("headers", [])
                if name.lower() == b"content-length"
            ),
            None,
        )
        if content_length is not None:
            try:
                if int(content_length) > self.max_request_bytes:
                    await _json_response(
                        send, 413, "Upload request exceeds the configured request limit."
                    )
                    return
            except ValueError:
                await _json_response(send, 400, "Invalid Content-Length header.")
                return

        consumed = 0

        async def limited_receive():
            nonlocal consumed
            message = await receive()
            if message["type"] == "http.request":
                consumed += len(message.get("body", b""))
                if consumed > self.max_request_bytes:
                    raise _RequestBodyTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _RequestBodyTooLarge:
            await _json_response(send, 413, "Upload request exceeds the configured request limit.")


class SensitiveRequestRateLimitMiddleware:
    """Shared PostgreSQL/SQLite fixed-window limits for sensitive routes."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    @staticmethod
    def _category(method: str, path: str, settings) -> tuple[str, int] | None:
        if method == "POST" and path in {"/login", "/admin/login", "/signup"}:
            return "auth", settings.auth_rate_limit_per_ip
        if method == "POST" and (
            path == "/join"
            or path == "/api/workspaces/join-invite"
            or path == "/api/groups/join-code"
        ):
            return "invite", settings.invite_rate_limit_per_ip
        if (
            method == "POST"
            and path in {"/api/documents/upload"}
            or (
                method == "POST"
                and path.startswith("/api/documents/")
                and path.endswith("/versions")
            )
            or (method == "POST" and path.endswith("/reprocess"))
        ):
            return "ingestion", settings.ingestion_rate_limit_per_ip
        if method == "GET" and path in {"/api/groups/search", "/api/workspaces/groups/search"}:
            return "discovery", settings.discovery_rate_limit_per_ip
        if (
            method == "POST"
            and path.startswith("/api/groups/")
            and (path.endswith("/join-requests") or path.endswith("/join-public"))
        ):
            return "invite", settings.invite_rate_limit_per_ip
        if (
            method == "POST"
            and path.startswith("/api/workspaces/")
            and (path.endswith("/join-requests") or path.endswith("/join-public"))
        ):
            return "invite", settings.invite_rate_limit_per_ip
        return None

    @staticmethod
    def _client_ip(scope, trusted_proxy_ips: list[str]) -> str:
        client = scope.get("client")
        peer = client[0] if client else "unknown"
        try:
            peer_address = ipaddress.ip_address(peer)
        except ValueError:
            return "unknown"
        trusted = False
        for entry in trusted_proxy_ips:
            try:
                network = ipaddress.ip_network(entry, strict=False)
                trusted = trusted or peer_address in network
            except ValueError:
                continue
        if trusted:
            forwarded = next(
                (
                    value
                    for name, value in scope.get("headers", [])
                    if name.lower() == b"x-forwarded-for"
                ),
                None,
            )
            if forwarded:
                candidates = [part.strip() for part in forwarded.decode("latin1").split(",")]
                for candidate in reversed(candidates):
                    try:
                        return str(ipaddress.ip_address(candidate))
                    except ValueError:
                        continue
        return str(peer_address)

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        app = scope.get("app")
        container = getattr(getattr(app, "state", None), "container", None)
        if container is None:
            await self.app(scope, receive, send)
            return
        if container.settings.deployment_mode == "local":
            await self.app(scope, receive, send)
            return
        rule = self._category(scope.get("method", ""), scope.get("path", ""), container.settings)
        if rule is None:
            await self.app(scope, receive, send)
            return

        category, limit = rule
        ip = self._client_ip(scope, container.settings.trusted_proxy_ips)
        key = f"{category}:ip:{ip}"
        headers = dict(scope.get("headers", []))
        cookie = headers.get(b"cookie", b"").decode("latin1")
        try:
            ip_allowed, ip_retry = await run_in_threadpool(
                consume_rate_limit,
                container.session_provider,
                key,
                limit=limit,
                window_seconds=container.settings.rate_limit_window_seconds,
            )
            account_allowed, account_retry = True, 1
            if cookie:
                account_limit = {
                    "auth": container.settings.auth_rate_limit_per_account,
                    "invite": container.settings.invite_rate_limit_per_account,
                    "discovery": container.settings.discovery_rate_limit_per_account,
                    "ingestion": container.settings.ingestion_rate_limit_per_account,
                }[category]
                account_allowed, account_retry = await run_in_threadpool(
                    consume_rate_limit,
                    container.session_provider,
                    f"{category}:session:{cookie}",
                    limit=account_limit,
                    window_seconds=container.settings.rate_limit_window_seconds,
                )
        except Exception:
            logger.exception("Rate-limit store unavailable; denying sensitive request.")
            await _json_response(send, 503, "Request protection is temporarily unavailable.")
            return
        if not ip_allowed or not account_allowed:
            retry_after = max(
                ip_retry if not ip_allowed else 0, account_retry if not account_allowed else 0
            )
            await _json_response(
                send,
                429,
                "Too many requests. Try again later.",
                retry_after=retry_after,
            )
            return
        await self.app(scope, receive, send)


class _RequestBodyTooLarge(Exception):
    pass
