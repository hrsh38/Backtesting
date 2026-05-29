"""Tiny in-memory sliding-window rate limiter.

Used to cap Claude-backed /chat calls so a stuck client loop can't rack up API
spend. This is per-process (fine for a single-user app on one uvicorn worker); a
multi-worker deploy would want a Redis-backed limiter instead.
"""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, status


class SlidingWindowLimiter:
    def __init__(self, max_calls: int, window_secs: float):
        self.max_calls = max_calls
        self.window = window_secs
        self._hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str = "global") -> None:
        now = time.monotonic()
        dq = self._hits[key]
        while dq and now - dq[0] > self.window:
            dq.popleft()
        if len(dq) >= self.max_calls:
            retry = int(self.window - (now - dq[0])) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many chat requests. Try again in {retry}s.",
                headers={"Retry-After": str(retry)},
            )
        dq.append(now)


# 20 chat turns per minute is plenty for a human but stops a runaway loop.
chat_limiter = SlidingWindowLimiter(max_calls=20, window_secs=60)


def chat_rate_limit() -> None:
    chat_limiter.check("chat")
