"""Thread-safe sliding-window rate limiter for public auth and webhook endpoints."""

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter keyed by client IP and route."""

    def __init__(self, max_requests: int = 20, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)


auth_rate_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)
workflow_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60)


def rate_limit_auth(request: Request) -> None:
    """FastAPI dependency enforcing rate limits on public auth endpoints."""
    client_host = request.client.host if request.client else "unknown"
    key = f"auth:{client_host}:{request.url.path}"
    auth_rate_limiter.check(key)


def rate_limit_workflow(request: Request) -> None:
    """FastAPI dependency enforcing rate limits on Phase 2 workflow mutation endpoints."""
    client_host = request.client.host if request.client else "unknown"
    key = f"workflow:{client_host}:{request.url.path}"
    workflow_rate_limiter.check(key)
