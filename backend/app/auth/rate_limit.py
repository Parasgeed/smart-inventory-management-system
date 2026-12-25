"""Lightweight, zero-dependency, thread-safe in-memory sliding-window rate limiter."""

from collections import deque
import ipaddress
import json
import os
import threading
import time
from typing import Callable, Deque, Dict, Optional
from urllib.parse import parse_qs

from fastapi import HTTPException, Request, status

_LOCK = threading.Lock()
_BUCKETS: Dict[str, Deque[float]] = {}
_MAX_BUCKETS = 10_000


def _trust_proxy_headers() -> bool:
    return os.getenv("TRUST_PROXY_HEADERS", "false").strip().lower() == "true"


def get_client_ip(request: Request) -> str:
    """Extract client IP, honoring the rightmost valid X-Forwarded-For entry only when opted in."""
    if _trust_proxy_headers():
        xff = request.headers.get("x-forwarded-for")
        if xff:
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            for candidate in reversed(parts):
                try:
                    return str(ipaddress.ip_address(candidate))
                except ValueError:
                    continue
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


async def _extract_email_hint(request: Request) -> Optional[str]:
    """Best-effort extraction of email/username from request body without consuming it."""
    content_type = (request.headers.get("content-type") or "").lower()
    if request.method not in ("POST", "PUT", "PATCH"):
        return None
    try:
        raw_body = await request.body()
    except Exception:
        return None
    if not raw_body or len(raw_body) > 16_384:
        return None

    try:
        if "application/json" in content_type:
            parsed = json.loads(raw_body)
            if isinstance(parsed, dict):
                val = parsed.get("email") or parsed.get("username")
                if isinstance(val, str) and val.strip():
                    return val.strip().lower()[:128]
        elif "application/x-www-form-urlencoded" in content_type:
            parsed_qs = parse_qs(raw_body.decode("utf-8", errors="ignore"))
            for field in ("email", "username"):
                values = parsed_qs.get(field)
                if values and values[0].strip():
                    return values[0].strip().lower()[:128]
    except Exception:
        return None
    return None


def _prune_buckets_locked(now: float, max_window: int) -> None:
    if len(_BUCKETS) < _MAX_BUCKETS:
        return
    cutoff = now - max_window
    stale_keys = [
        k for k, dq in _BUCKETS.items() if not dq or dq[-1] <= cutoff
    ]
    for k in stale_keys:
        _BUCKETS.pop(k, None)
    # Hard-cap memory: if still full after pruning stale entries, evict oldest buckets.
    while len(_BUCKETS) >= _MAX_BUCKETS:
        oldest_key = min(
            _BUCKETS,
            key=lambda k: _BUCKETS[k][-1] if _BUCKETS[k] else float("-inf"),
        )
        _BUCKETS.pop(oldest_key, None)


def reset_rate_limits() -> None:
    """Clear all in-memory rate limit buckets (intended for tests)."""
    with _LOCK:
        _BUCKETS.clear()


def rate_limit(
    key_prefix: str,
    max_requests: int,
    window_seconds: int,
    include_email: bool = False,
) -> Callable:
    """FastAPI dependency factory enforcing a sliding-window rate limit."""

    async def _dependency(request: Request) -> None:
        if os.getenv("DISABLE_RATE_LIMITING", "false").strip().lower() == "true":
            return

        ip = get_client_ip(request)
        bucket_key = f"{key_prefix}:{ip}"
        if include_email:
            email = await _extract_email_hint(request)
            if email:
                bucket_key = f"{bucket_key}:{email}"

        now = time.monotonic()
        cutoff = now - window_seconds

        with _LOCK:
            _prune_buckets_locked(now, max(window_seconds, 3600))
            dq = _BUCKETS.get(bucket_key)
            if dq is None:
                dq = deque()
                _BUCKETS[bucket_key] = dq

            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - dq[0])) + 1)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )

            dq.append(now)

    return _dependency
