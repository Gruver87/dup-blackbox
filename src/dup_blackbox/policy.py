"""Soft MCP policy — rate-limit only. Soft refuse, never hard ban."""

from __future__ import annotations

import time
from collections import deque
from typing import Any


class RateLimiter:
    """Sliding-window limiter for tools/call. Soft refuse (drop/score), not a ban."""

    def __init__(self, *, max_calls: int = 120, window_sec: float = 60.0) -> None:
        if max_calls < 1:
            raise ValueError("max_calls must be >= 1")
        if window_sec <= 0:
            raise ValueError("window_sec must be > 0")
        self.max_calls = int(max_calls)
        self.window_sec = float(window_sec)
        self._hits: deque[float] = deque()

    def allow(self, now: float | None = None) -> dict[str, Any]:
        ts = time.time() if now is None else float(now)
        cutoff = ts - self.window_sec
        while self._hits and self._hits[0] < cutoff:
            self._hits.popleft()
        if len(self._hits) >= self.max_calls:
            return {
                "allowed": False,
                "ready": False,
                "count": len(self._hits),
                "max_calls": self.max_calls,
                "window_sec": self.window_sec,
                "honesty": (
                    "policy.refuse: soft rate-limit — call not executed. "
                    "Not a hard ban / not PASS."
                ),
            }
        self._hits.append(ts)
        return {
            "allowed": True,
            "ready": False,
            "count": len(self._hits),
            "max_calls": self.max_calls,
            "window_sec": self.window_sec,
        }
