"""Honesty vocabulary linter for markdown / claim text (CI-friendly).

Bans PASS/soak theatre patterns. Exit semantics: findings → ok=false (not a quality PASS).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

# Shared with claims gate spirit — broader file lint patterns.
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("banned_pass", re.compile(r"\bPASS\b")),
    ("banned_soak", re.compile(r"\bsoak(?:ed|ing)?\b", re.IGNORECASE)),
    ("banned_authentic", re.compile(r"\bauthentic(?:ated)?\b", re.IGNORECASE)),
    ("banned_mainnet_ready", re.compile(r"\bmainnet[- ]?ready\b", re.IGNORECASE)),
    ("banned_ready_true", re.compile(r"\bready\s*[=:]\s*true\b", re.IGNORECASE)),
    ("banned_48h_claim", re.compile(r"\b48\s*h(?:our)?s?\s+(?:soak|pass)\b", re.IGNORECASE)),
]

# Allow-list lines that document the ban itself.
_ALLOW = re.compile(
    r"(≠\s*PASS|!=\s*PASS|not\s+PASS|never\s+PASS|bans?\s+PASS|"
    r"≠\s*soak|not\s+soak|never\s+soak|banned|refuse|honesty)",
    re.IGNORECASE,
)


def _iter_lines(path: Path) -> Iterable[tuple[int, str]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    for i, line in enumerate(text.splitlines(), start=1):
        yield i, line


def lint_text(text: str, *, source: str = "<text>") -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for i, line in enumerate(text.splitlines(), start=1):
        if _ALLOW.search(line):
            continue
        for rule, pat in _PATTERNS:
            if pat.search(line):
                findings.append(
                    {
                        "path": source,
                        "line": i,
                        "rule": rule,
                        "snippet": line.strip()[:160],
                    }
                )
    return findings


def lint_paths(paths: list[Path]) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    scanned: list[str] = []
    for path in paths:
        path = path.resolve()
        if path.is_dir():
            candidates = sorted(
                p
                for p in path.rglob("*")
                if p.is_file()
                and p.suffix.lower() in {".md", ".txt", ".rst", ".json"}
                and ".git" not in p.parts
                and "node_modules" not in p.parts
                and "__pycache__" not in p.parts
            )
        elif path.is_file():
            candidates = [path]
        else:
            continue
        for file in candidates:
            scanned.append(str(file))
            for i, line in _iter_lines(file):
                if _ALLOW.search(line):
                    continue
                for rule, pat in _PATTERNS:
                    if pat.search(line):
                        findings.append(
                            {
                                "path": str(file),
                                "line": i,
                                "rule": rule,
                                "snippet": line.strip()[:160],
                            }
                        )
    return {
        "ok": len(findings) == 0,
        "ready": False,
        "scanned": len(scanned),
        "findings": findings,
        "honesty": (
            "honesty lint fails closed on banned readiness vocabulary. "
            "ok=true means no banned phrases found — not product PASS / not soak."
        ),
    }
