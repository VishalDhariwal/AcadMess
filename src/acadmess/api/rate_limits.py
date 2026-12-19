"""Database-backed rate limiting shared by all application processes."""

import hashlib
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request, status
from sqlalchemy import case, delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from acadmess.db.models import RateLimitBucket

_TEST_BUCKETS: dict[str, tuple[datetime, int]] = {}
_TEST_BUCKETS_LOCK = threading.Lock()


def consume_rate_limit(
    session_provider: Callable[[], AbstractContextManager[Session]],
    key: str,
    *,
    limit: int,
    window_seconds: int,
    now: datetime | None = None,
) -> tuple[bool, int]:
    """Atomically consume a fixed-window slot; only a hash of ``key`` is persisted."""
    current = now or datetime.now(UTC)
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    cutoff = current - timedelta(seconds=window_seconds)
    with session_provider() as session:
        if not hasattr(session, "get_bind"):
            # Lightweight test-only session doubles have no shared database engine.
            test_digest = hashlib.sha256(f"{id(session_provider)}:{key}".encode()).hexdigest()
            with _TEST_BUCKETS_LOCK:
                started_at, count = _TEST_BUCKETS.get(test_digest, (current, 0))
                if started_at <= cutoff:
                    started_at, count = current, 0
                count += 1
                _TEST_BUCKETS[test_digest] = (started_at, count)
            retry_after = max(
                1,
                int((started_at + timedelta(seconds=window_seconds) - current).total_seconds()),
            )
            return count <= limit, retry_after
        dialect = session.get_bind().dialect.name
        if current.second == 0:
            session.execute(
                delete(RateLimitBucket).where(
                    RateLimitBucket.window_started_at
                    < current - timedelta(seconds=window_seconds * 2)
                )
            )
        insert = pg_insert if dialect == "postgresql" else sqlite_insert
        statement = insert(RateLimitBucket).values(
            key_hash=digest,
            window_started_at=current,
            request_count=1,
        )
        expired = RateLimitBucket.window_started_at <= cutoff
        statement = statement.on_conflict_do_update(
            index_elements=[RateLimitBucket.key_hash],
            set_={
                "window_started_at": case(
                    (expired, current), else_=RateLimitBucket.window_started_at
                ),
                "request_count": case((expired, 1), else_=RateLimitBucket.request_count + 1),
            },
        ).returning(RateLimitBucket.window_started_at, RateLimitBucket.request_count)
        started_at, count = session.execute(statement).one()

    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=UTC)
    retry_after = max(
        1,
        int((started_at + timedelta(seconds=window_seconds) - current).total_seconds()),
    )
    return count <= limit, retry_after


def enforce_account_limit(request: Request, category: str, account_key: str) -> None:
    """Consume an account-keyed shared bucket after request fields have been parsed."""
    settings = request.app.state.container.settings
    if settings.deployment_mode == "local":
        return
    if category == "auth":
        limit = settings.auth_rate_limit_per_account
    elif category == "discovery":
        limit = settings.discovery_rate_limit_per_account
    elif category == "ingestion":
        limit = settings.ingestion_rate_limit_per_account
    else:
        limit = settings.invite_rate_limit_per_account
    try:
        allowed, retry_after = consume_rate_limit(
            request.app.state.container.session_provider,
            f"{category}:account:{account_key.strip().casefold()}",
            limit=limit,
            window_seconds=settings.rate_limit_window_seconds,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Request protection is temporarily unavailable.",
        ) from exc
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )
