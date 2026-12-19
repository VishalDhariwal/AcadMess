"""In-process ngrok tunnel management for Local Edition UI setup."""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import os
import re
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_TUNNEL_LOCK = threading.Lock()
_ACTIVE_LISTENER: Any = None
_ACTIVE_URL: str | None = None
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def _token_file_path(settings: Any) -> Path:
    """Persist the local ngrok authtoken beside storage inside the data volume."""
    storage_root = Path(getattr(settings, "storage_root", "./data/storage"))
    return storage_root.parent / ".ngrok_token"


def clean_ngrok_token(raw_token: str) -> str:
    """Strip whitespace and control characters from a pasted ngrok authtoken."""
    return _CONTROL_CHARS_RE.sub("", raw_token or "").strip()


def validate_ngrok_token_format(token: str) -> str:
    """Validate and return a sanitized ngrok authtoken or raise ValueError."""
    cleaned = clean_ngrok_token(token)
    if not cleaned:
        raise ValueError("Please paste your ngrok authtoken.")
    if any(ch.isspace() for ch in cleaned):
        raise ValueError("ngrok authtoken cannot contain spaces or line breaks.")
    if len(cleaned) < 16 or len(cleaned) > 256:
        raise ValueError("That does not look like a valid ngrok authtoken.")
    return cleaned


def load_saved_ngrok_token(settings: Any) -> str | None:
    """Return NGROK_AUTHTOKEN from environment or the persisted local token file."""
    env_token = clean_ngrok_token(os.environ.get("NGROK_AUTHTOKEN", ""))
    if env_token:
        return env_token
    path = _token_file_path(settings)
    try:
        if path.is_file():
            saved = clean_ngrok_token(path.read_text(encoding="utf-8"))
            if saved:
                return saved
    except OSError:
        logger.warning("Could not read saved ngrok token file.")
    return None


def save_ngrok_token(settings: Any, token: str) -> Path:
    """Atomically write the local ngrok authtoken with owner-only permissions."""
    cleaned = validate_ngrok_token_format(token)
    path = _token_file_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f"{cleaned}\n")
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    os.chmod(tmp_path, 0o600)
    os.replace(tmp_path, path)
    return path


def get_active_tunnel_url() -> str | None:
    """Return the active ngrok HTTPS base URL managed by this process, if any."""
    with _TUNNEL_LOCK:
        return _ACTIVE_URL


def _friendly_ngrok_error(exc: Exception, token: str) -> str:
    """Convert raw ngrok SDK errors into concise messages without leaking secrets."""
    msg = str(exc)
    if token:
        msg = msg.replace(token, "[redacted]")
    low = msg.lower()
    if "authtoken" in low or "err_ngrok_105" in low or "err_ngrok_107" in low:
        return "Invalid ngrok authtoken. Double-check the token from your ngrok dashboard."
    if "err_ngrok_108" in low or "simultaneous" in low or "limit" in low:
        return (
            "Your ngrok account already has an active tunnel session running. "
            "Stop the other session or check your ngrok dashboard."
        )
    if "dns" in low or "connect" in low or "network" in low or "timeout" in low:
        return "Could not reach ngrok servers. Check your internet connection and try again."
    return "Could not start ngrok tunnel. Verify your authtoken and try again."


def start_ngrok_tunnel(token: str, *, target_url: str | None = None) -> str:
    """Verify the authtoken by opening an ngrok HTTPS tunnel to the MCP gateway."""
    cleaned = validate_ngrok_token_format(token)
    upstream = (
        target_url
        or os.environ.get("ACADMESS_NGROK_UI_TARGET", "").strip()
        or "http://mcp-gateway:8080"
    )
    try:
        import ngrok  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "The ngrok SDK is not installed in this environment. "
            "Rebuild or update your AcadMess Docker image."
        ) from exc

    global _ACTIVE_LISTENER, _ACTIVE_URL
    with _TUNNEL_LOCK:
        prev_listener = _ACTIVE_LISTENER
        if prev_listener is not None:
            try:
                prev_listener.close()
            except Exception:
                logger.debug("Ignoring error closing previous ngrok listener.")
            _ACTIVE_LISTENER = None
            _ACTIVE_URL = None

        try:
            try:
                asyncio.get_running_loop()
                in_event_loop = True
            except RuntimeError:
                in_event_loop = False

            if in_event_loop:
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    listener = pool.submit(ngrok.forward, upstream, authtoken=cleaned).result()
            else:
                listener = ngrok.forward(upstream, authtoken=cleaned)
        except Exception as exc:
            logger.warning("ngrok tunnel startup failed: %s", type(exc).__name__)
            raise ValueError(_friendly_ngrok_error(exc, cleaned)) from exc

        raw_url = str(listener.url() or "").rstrip("/")
        if not raw_url.startswith("https://"):
            try:
                listener.close()
            except Exception:
                pass
            raise ValueError("ngrok did not return a valid HTTPS URL.")

        _ACTIVE_LISTENER = listener
        _ACTIVE_URL = raw_url
        logger.info("ngrok tunnel established at %s (upstream=%s)", raw_url, upstream)
        return raw_url


def stop_ngrok_tunnel() -> None:
    """Close the active in-process ngrok tunnel, if running."""
    global _ACTIVE_LISTENER, _ACTIVE_URL
    with _TUNNEL_LOCK:
        listener = _ACTIVE_LISTENER
        _ACTIVE_LISTENER = None
        _ACTIVE_URL = None
    if listener is not None:
        try:
            listener.close()
        except Exception:
            logger.debug("Ignoring error closing ngrok listener on shutdown.")
