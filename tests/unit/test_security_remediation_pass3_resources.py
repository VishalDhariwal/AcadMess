"""Resource-protection regressions for uploads, shared throttles and invite entropy."""

import io
import zipfile
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import fitz
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from acadmess.api.rate_limits import consume_rate_limit, enforce_account_limit
from acadmess.api.resource_middleware import (
    SensitiveRequestRateLimitMiddleware,
    UploadRequestSizeLimitMiddleware,
)
from acadmess.api.routes_documents import _stage_validated_upload, _validate_upload_content
from acadmess.config import Settings
from acadmess.db.models import RateLimitBucket


def _pdf_bytes(page_count: int = 1) -> bytes:
    document = fitz.open()
    for _ in range(page_count):
        document.new_page()
    data = document.tobytes()
    document.close()
    return data


def _sqlite_rate_store(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'rate-limit.sqlite'}")
    RateLimitBucket.__table__.create(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    @contextmanager
    def provider():
        session = factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    return provider, engine


def test_upload_is_stream_staged_and_rejects_size_type_and_page_abuse(tmp_path) -> None:
    settings = Settings(max_upload_mb=1, max_request_body_mb=2)
    from starlette.datastructures import UploadFile

    good = UploadFile(file=io.BytesIO(_pdf_bytes()), filename="../lecture.pdf")
    with _stage_validated_upload(good, settings) as (filename, staged, size, digest):
        assert filename == "lecture.pdf"
        assert staged.name == "upload.pdf"
        assert staged.stat().st_size == size
        assert len(digest) == 64

    wrong_content = UploadFile(
        file=io.BytesIO(b"<script>not a pdf</script>"), filename="lecture.pdf"
    )
    with pytest.raises(HTTPException) as exc:
        with _stage_validated_upload(wrong_content, settings):
            pass
    assert exc.value.status_code == 415

    oversized = UploadFile(
        file=io.BytesIO(b"%PDF-" + b"x" * (1024 * 1024 + 1)), filename="large.pdf"
    )
    with pytest.raises(HTTPException) as exc:
        with _stage_validated_upload(oversized, settings):
            pass
    assert exc.value.status_code == 413

    two_pages = tmp_path / "two.pdf"
    two_pages.write_bytes(_pdf_bytes(2))
    with pytest.raises(HTTPException) as exc:
        _validate_upload_content(
            two_pages, ".pdf", settings.model_copy(update={"max_document_pages": 1})
        )
    assert exc.value.status_code == 413


def test_ooxml_archive_expansion_and_entry_limits(tmp_path) -> None:
    path = tmp_path / "bomb.docx"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", b"types")
        archive.writestr("word/document.xml", b"0" * 100_000)
    config = Settings(
        max_archive_expanded_mb=1,
        max_archive_compression_ratio=5,
    )
    with pytest.raises(HTTPException) as exc:
        _validate_upload_content(path, ".docx", config)
    assert exc.value.status_code == 413


def test_rate_limits_share_database_state_and_expire(tmp_path) -> None:
    provider_a, engine = _sqlite_rate_store(tmp_path)
    provider_b = provider_a
    now = datetime(2026, 12, 18, tzinfo=UTC)
    assert consume_rate_limit(
        provider_a, "login:user@example.test", limit=2, window_seconds=60, now=now
    )[0]
    assert consume_rate_limit(
        provider_b, "login:user@example.test", limit=2, window_seconds=60, now=now
    )[0]
    allowed, retry = consume_rate_limit(
        provider_b, "login:user@example.test", limit=2, window_seconds=60, now=now
    )
    assert not allowed and 1 <= retry <= 60
    assert consume_rate_limit(
        provider_a,
        "login:user@example.test",
        limit=2,
        window_seconds=60,
        now=now + timedelta(seconds=61),
    )[0]
    engine.dispose()


def test_oversized_post_is_rejected_and_forwarded_ip_requires_trust_config() -> None:
    async def endpoint(request: Request):
        await request.body()
        return PlainTextResponse("processed")

    app = Starlette(routes=[Route("/upload", endpoint, methods=["POST"])])
    app.add_middleware(UploadRequestSizeLimitMiddleware, max_request_bytes=8)
    with TestClient(app) as client:
        response = client.post("/upload", content=b"0123456789")
    assert response.status_code == 413

    scope = {
        "client": ("198.51.100.8", 5000),
        "headers": [(b"x-forwarded-for", b"203.0.113.4")],
    }
    assert SensitiveRequestRateLimitMiddleware._client_ip(scope, []) == "198.51.100.8"
    assert (
        SensitiveRequestRateLimitMiddleware._client_ip(scope, ["198.51.100.0/24"]) == "203.0.113.4"
    )


def test_sensitive_auth_account_limit_returns_429_with_retry_after(tmp_path) -> None:
    provider, engine = _sqlite_rate_store(tmp_path)
    container = SimpleNamespace(
        settings=Settings(
            public_base_url="http://127.0.0.1:8080",
            auth_rate_limit_per_account=1,
            rate_limit_window_seconds=60,
        ),
        session_provider=provider,
    )
    app = Starlette()
    app.state.container = container
    request = Request(
        {"type": "http", "app": app, "headers": [], "method": "POST", "path": "/login"}
    )
    enforce_account_limit(request, "auth", "user@example.test")
    with pytest.raises(HTTPException) as exc:
        enforce_account_limit(request, "auth", "USER@example.test")
    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) > 0
    engine.dispose()


def test_sensitive_middleware_bypasses_local_but_enforces_hosted_ip_limit(tmp_path) -> None:
    for mode, expected_statuses in (("local", [200, 200]), ("hosted", [200, 429])):
        mode_dir = tmp_path / mode
        mode_dir.mkdir()
        provider, engine = _sqlite_rate_store(mode_dir)
        container = SimpleNamespace(
            settings=SimpleNamespace(
                deployment_mode=mode,
                auth_rate_limit_per_ip=1,
                trusted_proxy_ips=[],
                rate_limit_window_seconds=60,
            ),
            session_provider=provider,
        )
        app = Starlette(
            routes=[
                Route("/login", lambda request: PlainTextResponse("ok"), methods=["POST"])
            ]
        )
        app.state.container = container
        app.add_middleware(SensitiveRequestRateLimitMiddleware)
        with TestClient(app) as client:
            statuses = [client.post("/login").status_code for _ in range(2)]
        assert statuses == expected_statuses
        engine.dispose()


def test_enforce_account_limit_bypasses_local_mode(tmp_path) -> None:
    provider, engine = _sqlite_rate_store(tmp_path)
    container = SimpleNamespace(
        settings=SimpleNamespace(
            deployment_mode="local",
            auth_rate_limit_per_account=1,
            rate_limit_window_seconds=60,
        ),
        session_provider=provider,
    )
    app = Starlette()
    app.state.container = container
    request = Request(
        {"type": "http", "app": app, "headers": [], "method": "POST", "path": "/login"}
    )
    enforce_account_limit(request, "auth", "user@example.test")
    enforce_account_limit(request, "auth", "user@example.test")
    with provider() as session:
        assert session.query(RateLimitBucket).count() == 0
    engine.dispose()
