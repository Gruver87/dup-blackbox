"""Honesty vocabulary linter for markdown / claim text (CI-friendly).

Bans PASS/soak theatre patterns. Exit semantics: findings → ok=false (not a quality PASS).
"""

from __future__ import annotations

import json
import re
import time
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
        "schema": "dup.blackbox.lint/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": len(findings) == 0,
        "ready": False,
        "scanned": len(scanned),
        "findings": findings,
        "honesty": (
            "honesty lint fails closed on banned readiness vocabulary. "
            "ok=true means no banned phrases found — not product PASS / not soak."
        ),
    }


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_lint_html(data: dict[str, Any]) -> str:
    """Minimal HTML honesty-lint report — honesty banner first; never paints PASS."""
    findings = data.get("findings") or []
    rows = "".join(
        "<tr>"
        f"<td><code>{_esc(f.get('path'))}</code></td>"
        f"<td>{_esc(f.get('line'))}</td>"
        f"<td>{_esc(f.get('rule'))}</td>"
        f"<td>{_esc(f.get('snippet'))}</td>"
        "</tr>"
        for f in findings[:200]
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox honesty lint — not product PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;font-size:0.75rem;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
.ok{{color:#67e8f9;}}.bad{{color:#f07178;}}
</style></head><body>
<h1>DUP BlackBox honesty lint</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill {'ok' if data.get('ok') else 'bad'}">ok={_esc(data.get("ok"))}</span>
<span class="pill">scanned={_esc(data.get("scanned"))}</span>
<span class="pill">findings={_esc(len(findings))}</span></p>
<table>
<thead><tr><th>path</th><th>line</th><th>rule</th><th>snippet</th></tr></thead>
<tbody>
{rows or "<tr><td colspan='4' class='muted'>(no findings)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_lint_report(data: dict[str, Any], dest: Path, *, fmt: str = "json") -> dict[str, Any]:
    """Write honesty-lint results as JSON or HTML. ok≠product PASS."""
    out = dict(data)
    out.setdefault("schema", "dup.blackbox.lint/1")
    out.setdefault("generated_utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    out["ready"] = False
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_lint_html(out), encoding="utf-8")
    else:
        dest.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out["written"] = str(dest)
    out["format"] = fmt
    return out
