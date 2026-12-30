"""In-process sliding-window rate limiter for API & scenario write protection (SEC-10)."""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class SlidingWindowRateLimiter:
    """Thread-safe per-(client_key, bucket) sliding-window rate limiter."""

    def __init__(self, *, window_seconds: int = 60) -> None:
        self._window_seconds = max(1, window_seconds)
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def check(self, client_key: str, bucket: str, limit: int) -> RateLimitDecision:
        now = time.monotonic()
        cutoff = now - self._window_seconds
        key = (client_key, bucket)
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                oldest = dq[0]
                retry_after = max(1, math.ceil(self._window_seconds - (now - oldest)))
                return RateLimitDecision(
                    allowed=False,
                    limit=limit,
                    remaining=0,
                    retry_after_seconds=retry_after,
                )
            dq.append(now)
            remaining = max(0, limit - len(dq))
            return RateLimitDecision(
                allowed=True,
                limit=limit,
                remaining=remaining,
                retry_after_seconds=0,
            )


_DEFAULT_LIMITER = SlidingWindowRateLimiter(window_seconds=60)


def get_rate_limiter() -> SlidingWindowRateLimiter:
    return _DEFAULT_LIMITER
