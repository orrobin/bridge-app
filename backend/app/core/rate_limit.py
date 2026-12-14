"""Small in-memory sliding-window rate limiter.

Good enough for a single backend instance. With several instances, move the
counters to Redis (REDIS_URL is already configured) so limits are shared.
"""

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request, status

from app.core.config import get_settings

_hits: dict[str, deque[float]] = defaultdict(deque)
_lock = Lock()


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def reset_rate_limits() -> None:
    with _lock:
        _hits.clear()


def rate_limit(name: str, limit: int, window_seconds: int):
    """FastAPI dependency factory: at most `limit` calls per client per window."""

    def dependency(request: Request) -> None:
        if not get_settings().rate_limit_enabled:
            return
        key = f"{name}:{_client_key(request)}"
        now = time.monotonic()
        with _lock:
            hits = _hits[key]
            while hits and now - hits[0] > window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                retry_after = int(window_seconds - (now - hits[0])) + 1
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests, try again later",
                    headers={"Retry-After": str(retry_after)},
                )
            hits.append(now)

    return dependency
