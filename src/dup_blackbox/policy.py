"""Soft MCP policy — rate-limit + optional tool denylist. Soft refuse, never hard ban."""

from __future__ import annotations

import fnmatch
import time
from collections import deque
from typing import Any, Iterable

# Named presets (still soft-refuse only).
POLICY_PROFILES: dict[str, dict[str, float | int]] = {
    "default": {"max_calls": 120, "window_sec": 60.0},
    "strict": {"max_calls": 30, "window_sec": 60.0},
    "off": {"max_calls": 0, "window_sec": 60.0},
}


def limiter_from_policy(name: str) -> "RateLimiter | None":
    """Build a RateLimiter from a profile name, or None when policy is off."""
    key = (name or "default").strip().lower()
    if key not in POLICY_PROFILES:
        raise ValueError(f"unknown policy profile: {name} (use default|strict|off)")
    cfg = POLICY_PROFILES[key]
    max_calls = int(cfg["max_calls"])
    if max_calls <= 0:
        return None
    return RateLimiter(max_calls=max_calls, window_sec=float(cfg["window_sec"]))


class ToolDenyList:
    """Soft per-tool refuses via exact or fnmatch patterns. Never a hard ban."""

    def __init__(self, patterns: Iterable[str] | None = None) -> None:
        self.patterns = [p.strip() for p in (patterns or []) if p and str(p).strip()]

    def check(self, tool_name: str) -> dict[str, Any]:
        name = str(tool_name or "")
        for pat in self.patterns:
            if name == pat or fnmatch.fnmatch(name, pat):
                return {
                    "allowed": False,
                    "ready": False,
                    "tool": name,
                    "pattern": pat,
                    "honesty": (
                        "policy.refuse: soft tool deny — call not executed. "
                        "Not a hard ban / not PASS."
                    ),
                }
        return {"allowed": True, "ready": False, "tool": name}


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
