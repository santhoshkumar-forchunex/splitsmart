"""A small in-memory sliding-window rate limiter for login and registration.

One process, one dict: enough for this single-server app. Behind several workers or servers a
shared store (for example Redis) would be needed; see REPORT-LEVEL2.md, limitations.
"""

import math
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request


def _parse(setting: str) -> tuple[int, float]:
    """'10/300' -> 10 attempts per 300 seconds."""
    attempts, _, seconds = setting.partition("/")
    return int(attempts), float(seconds)


class RateLimiter:
    MAX_KEYS = 10_000  # bound memory if many different clients hit the endpoint

    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> int | None:
        """Count one attempt. Returns None if allowed, or the seconds to wait if over the limit."""
        now = self.clock()
        with self._lock:
            if len(self._hits) >= self.MAX_KEYS:
                self._purge(now)
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return max(1, math.ceil(hits[0] + self.window - now))
            hits.append(now)
            return None

    def _purge(self, now: float) -> None:
        for key in [k for k, v in self._hits.items() if not v or v[-1] <= now - self.window]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


auth_limiter = RateLimiter(*_parse(os.environ.get("SPLITSMART_AUTH_RATE", "10/300")))


def client_ip(request: Request) -> str:
    # The direct peer address. X-Forwarded-For is not trusted: anyone can send it.
    return request.client.host if request.client else "unknown"


def limit_auth_attempts(request: Request) -> None:
    wait = auth_limiter.hit(client_ip(request))
    if wait is not None:
        minutes = math.ceil(wait / 60)
        raise HTTPException(
            status_code=429,
            detail=f"Too many login attempts. Please try again in {minutes} minute{'s' if minutes != 1 else ''}.",
            headers={"Retry-After": str(wait)},
        )


AuthRateLimit = Annotated[None, Depends(limit_auth_attempts)]
