"""In-memory sliding-window rate limiter for AI endpoints."""

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, status


class SlidingWindowRateLimiter:
    """Thread-safe per-user sliding window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_rate_limit(self, key: str) -> None:
        """Raise 429 Too Many Requests if the key exceeds its window allowance."""
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            timestamps = self._requests[key]
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= self.max_requests:
                retry_after = max(1, int(timestamps[0] + self.window_seconds - now))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded. Try again in {retry_after} seconds.",
                    headers={"Retry-After": str(retry_after)},
                )
            timestamps.append(now)


_ai_rate_limiter: SlidingWindowRateLimiter | None = None


def get_ai_rate_limiter() -> SlidingWindowRateLimiter:
    """Return singleton rate limiter configured from application settings."""
    global _ai_rate_limiter
    if _ai_rate_limiter is None:
        from app.core.config import get_settings

        settings = get_settings()
        _ai_rate_limiter = SlidingWindowRateLimiter(
            max_requests=settings.AI_RATE_LIMIT_REQUESTS,
            window_seconds=settings.AI_RATE_LIMIT_WINDOW_SECONDS,
        )
    return _ai_rate_limiter
