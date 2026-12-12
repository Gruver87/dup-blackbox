"""Soft MCP policy — rate-limit + optional tool denylist. Soft refuse, never hard ban."""

from __future__ import annotations

import fnmatch
import json
import re
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

# Named presets (still soft-refuse only).
POLICY_PROFILES: dict[str, dict[str, float | int]] = {
    "default": {"max_calls": 120, "window_sec": 60.0},
    "strict": {"max_calls": 30, "window_sec": 60.0},
    "off": {"max_calls": 0, "window_sec": 60.0},
}

POLICY_SCHEMA = "dup.blackbox.policy/1"
_ALLOWED_TOP_KEYS = frozenset({"schema", "profile", "rate", "deny_tools"})
_ALLOWED_RATE_KEYS = frozenset({"max_calls", "window_sec"})


@dataclass
class PolicySpec:
    """Resolved soft-policy knobs from a named profile and/or structured file."""

    profile: str = "default"
    max_calls: int | None = None  # None → use profile; 0 → limiter off
    window_sec: float | None = None
    deny_tools: list[str] = field(default_factory=list)
    source: str = ""  # path or "profile:<name>"

    def to_public(self) -> dict[str, Any]:
        return {
            "schema": POLICY_SCHEMA,
            "ready": False,
            "profile": self.profile,
            "max_calls": self.max_calls,
            "window_sec": self.window_sec,
            "deny_tools": list(self.deny_tools),
            "source": self.source,
            "honesty": (
                "Structured soft policy only — policy.refuse, never hard ban / never PASS."
            ),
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


def limiter_from_spec(spec: PolicySpec) -> "RateLimiter | None":
    """Build limiter from a PolicySpec (file + profile merge)."""
    if spec.max_calls is not None:
        if int(spec.max_calls) <= 0:
            return None
        window = float(spec.window_sec if spec.window_sec is not None else 60.0)
        return RateLimiter(max_calls=int(spec.max_calls), window_sec=window)
    return limiter_from_policy(spec.profile)


def deny_from_spec(spec: PolicySpec, extra: Iterable[str] | None = None) -> "ToolDenyList":
    patterns = list(spec.deny_tools)
    if extra:
        patterns.extend(p for p in extra if p and str(p).strip())
    return ToolDenyList(patterns)


def resolve_runtime_policy(
    *,
    profile: str = "default",
    policy_file: Path | str | None = None,
    rate_limit: int = -1,
    rate_window: float = 60.0,
    deny_tools: Iterable[str] | None = None,
) -> tuple["RateLimiter | None", "ToolDenyList", PolicySpec]:
    """
    Merge CLI knobs with an optional structured policy file.

    Precedence: CLI --rate-limit (>=0) overrides file/profile rate;
    --deny-tool patterns are unioned with file deny_tools (soft refuse only).
    """
    if policy_file:
        spec = load_policy_file(policy_file, base_profile=profile)
    else:
        key = (profile or "default").strip().lower()
        if key not in POLICY_PROFILES:
            raise ValueError(f"unknown policy profile: {profile} (use default|strict|off)")
        cfg = POLICY_PROFILES[key]
        spec = PolicySpec(
            profile=key,
            max_calls=int(cfg["max_calls"]),
            window_sec=float(cfg["window_sec"]),
            deny_tools=[],
            source=f"profile:{key}",
        )

    if int(rate_limit) >= 0:
        spec.max_calls = int(rate_limit)
        spec.window_sec = float(rate_window)

    limiter = limiter_from_spec(spec)
    deny = deny_from_spec(spec, extra=deny_tools)
    return limiter, deny, spec


def load_policy_file(
    path: Path | str,
    *,
    base_profile: str = "default",
) -> PolicySpec:
    """Load dup.blackbox.policy/1 from JSON or a restricted YAML subset (no PyYAML dep)."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"policy file not found: {p}")
    text = p.read_text(encoding="utf-8")
    suffix = p.suffix.lower()
    if suffix == ".json":
        raw = json.loads(text)
    elif suffix in {".yaml", ".yml"}:
        raw = _load_simple_yaml(text)
    else:
        # Fail closed: refuse unknown extensions (no silent JSON guess).
        raise ValueError(f"unsupported policy extension: {suffix} (use .yaml/.yml/.json)")

    if not isinstance(raw, dict):
        raise ValueError("policy file root must be a mapping")
    unknown = set(raw.keys()) - _ALLOWED_TOP_KEYS
    if unknown:
        raise ValueError(f"unknown policy keys: {sorted(unknown)}")

    schema = raw.get("schema", POLICY_SCHEMA)
    if schema != POLICY_SCHEMA:
        raise ValueError(f"unsupported policy schema: {schema!r} (want {POLICY_SCHEMA})")

    profile = str(raw.get("profile") or base_profile or "default").strip().lower()
    if profile not in POLICY_PROFILES:
        raise ValueError(f"unknown policy profile: {profile} (use default|strict|off)")

    cfg = POLICY_PROFILES[profile]
    max_calls = int(cfg["max_calls"])
    window_sec = float(cfg["window_sec"])

    rate = raw.get("rate")
    if rate is not None:
        if not isinstance(rate, dict):
            raise ValueError("rate must be a mapping")
        bad = set(rate.keys()) - _ALLOWED_RATE_KEYS
        if bad:
            raise ValueError(f"unknown rate keys: {sorted(bad)}")
        if "max_calls" in rate:
            max_calls = int(rate["max_calls"])
            if max_calls < 0:
                raise ValueError("rate.max_calls must be >= 0")
        if "window_sec" in rate:
            window_sec = float(rate["window_sec"])
            if window_sec <= 0:
                raise ValueError("rate.window_sec must be > 0")

    deny_raw = raw.get("deny_tools")
    deny_tools: list[str] = []
    if deny_raw is not None:
        if not isinstance(deny_raw, list):
            raise ValueError("deny_tools must be a list of strings")
        for item in deny_raw:
            if not isinstance(item, str) or not item.strip():
                raise ValueError("deny_tools entries must be non-empty strings")
            deny_tools.append(item.strip())

    return PolicySpec(
        profile=profile,
        max_calls=max_calls,
        window_sec=window_sec,
        deny_tools=deny_tools,
        source=str(p.resolve()),
    )


def _load_simple_yaml(text: str) -> dict[str, Any]:
    """
    Restricted YAML subset for policy files only.

    Supports: top-level mapping, one nested mapping (rate), string lists,
    scalars (str/int/float/bool/null), # comments. No anchors, tags, or
    multiline blocks — fail closed on unsupported syntax.
    """
    lines: list[tuple[int, str]] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        if re.search(r"(^|\s)([&*!|>]|<<)", raw):
            raise ValueError(f"unsupported YAML syntax at line {lineno}")
        # strip comments outside quotes (simple: no nested quote games)
        if "#" in raw:
            in_q = False
            qch = ""
            cut = len(raw)
            i = 0
            while i < len(raw):
                ch = raw[i]
                if in_q:
                    if ch == qch:
                        in_q = False
                    elif ch == "\\" and i + 1 < len(raw):
                        i += 1
                else:
                    if ch in ('"', "'"):
                        in_q = True
                        qch = ch
                    elif ch == "#":
                        cut = i
                        break
                i += 1
            raw = raw[:cut]
        if not raw.strip():
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if "\t" in raw[:indent]:
            raise ValueError(f"tabs not allowed in policy YAML (line {lineno})")
        lines.append((indent, raw.strip()))

    if not lines:
        raise ValueError("empty policy YAML")

    root: dict[str, Any] = {}
    i = 0
    base_indent = lines[0][0]
    if base_indent != 0:
        raise ValueError("policy YAML must start at column 0")

    while i < len(lines):
        indent, content = lines[i]
        if indent != 0:
            raise ValueError(f"unexpected indent at top level: {content!r}")
        if content.startswith("- "):
            raise ValueError("root must be a mapping, not a list")
        if ":" not in content:
            raise ValueError(f"expected key: value at {content!r}")
        key, _, rest = content.partition(":")
        key = key.strip()
        rest = rest.strip()
        if not key:
            raise ValueError("empty key in policy YAML")
        i += 1
        if rest:
            root[key] = _parse_yaml_scalar(rest)
            continue
        # nested block
        if i >= len(lines) or lines[i][0] <= 0:
            root[key] = {}
            continue
        child_indent = lines[i][0]
        if lines[i][1].startswith("- "):
            items: list[Any] = []
            while i < len(lines) and lines[i][0] == child_indent and lines[i][1].startswith("- "):
                items.append(_parse_yaml_scalar(lines[i][1][2:].strip()))
                i += 1
            root[key] = items
        else:
            nested: dict[str, Any] = {}
            while i < len(lines) and lines[i][0] == child_indent:
                c_indent, c_content = lines[i]
                if c_content.startswith("- "):
                    raise ValueError(f"mixed list/map under {key!r}")
                if ":" not in c_content:
                    raise ValueError(f"expected key: value under {key!r}")
                ck, _, cv = c_content.partition(":")
                ck = ck.strip()
                cv = cv.strip()
                if not ck:
                    raise ValueError(f"empty nested key under {key!r}")
                if not cv:
                    raise ValueError(f"nested empty values not supported under {key!r}")
                nested[ck] = _parse_yaml_scalar(cv)
                i += 1
                if i < len(lines) and lines[i][0] > child_indent:
                    raise ValueError("only one nesting level supported in policy YAML")
            root[key] = nested
    return root


def _parse_yaml_scalar(s: str) -> Any:
    if s == "" or s in {"null", "Null", "NULL", "~"}:
        return None
    if s in {"true", "True"}:
        return True
    if s in {"false", "False"}:
        return False
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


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


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_policy_html(data: dict[str, Any]) -> str:
    """Minimal HTML resolved-policy view — honesty banner first; never paints PASS."""
    deny = data.get("deny_patterns") or data.get("deny_tools") or []
    deny_lis = "".join(f"<li><code>{_esc(p)}</code></li>" for p in deny)
    limiter = data.get("limiter")
    lim = "off" if limiter is None else f"{limiter.get('max_calls')}/{limiter.get('window_sec')}s"
    profiles = ", ".join(_esc(p) for p in (data.get("known_profiles") or []))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox policy — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox policy</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">ok={_esc(data.get("ok"))}</span>
<span class="pill">profile={_esc(data.get("profile"))}</span>
<span class="pill">limiter={_esc(lim)}</span></p>
<p>source: <code>{_esc(data.get("source"))}</code><br/>
schema: <code>{_esc(data.get("schema"))}</code><br/>
known profiles: {_esc(profiles)}</p>
<h2>deny_tools</h2>
<ul>{deny_lis or "<li class='muted'>(none)</li>"}</ul>
</body></html>
"""


def write_policy_report(data: dict[str, Any], dest: Path, *, fmt: str = "json") -> dict[str, Any]:
    """Write a resolved soft-policy inspection report (JSON or HTML)."""
    out = dict(data)
    out.setdefault("schema", POLICY_SCHEMA)
    out.setdefault("generated_utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    out["ready"] = False
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_policy_html(out), encoding="utf-8")
    else:
        dest.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out["written"] = str(dest)
    out["format"] = fmt
    return out
