"""Observed failure inventory — tool is_error + *.error kinds; never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal


def _is_error_kind(kind: str) -> bool:
    return kind.endswith(".error") or kind == "mcp.tools.error"


def build_failures(
    journal: SessionJournal,
    *,
    limit: int = 0,
) -> dict[str, Any]:
    """List tool results with is_error and events whose kind marks an error.

    Observation inventory — contradicts readiness theatre; never PASS.
    """
    rows: list[dict[str, Any]] = []
    tool_errors = 0
    kind_errors = 0
    matched = 0
    for e in journal.iter_events():
        payload = e.payload if isinstance(e.payload, dict) else {}
        source = ""
        if e.kind == "mcp.tools.result" and bool(payload.get("is_error")):
            source = "tool_is_error"
            tool_errors += 1
        elif _is_error_kind(e.kind):
            source = "kind_error"
            kind_errors += 1
        else:
            continue
        matched += 1
        if limit and len(rows) >= int(limit):
            continue
        rows.append(
            {
                "seq": e.seq,
                "ts": e.ts,
                "kind": e.kind,
                "source": source,
                "name": payload.get("name"),
                "call_id": payload.get("call_id"),
                "is_error": bool(payload.get("is_error"))
                if e.kind == "mcp.tools.result"
                else None,
                "event_hash": e.event_hash,
            }
        )
    return {
        "schema": "dup.blackbox.failures/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "matched": matched,
        "returned": len(rows),
        "tool_errors": tool_errors,
        "kind_errors": kind_errors,
        "filter": {"limit": limit or None},
        "failures": rows,
        "honesty": (
            "Failures inventories mcp.tools.result is_error=true and *.error kinds. "
            "Observation of faults — not PASS / not soak / not authentic."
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


def render_html(data: dict[str, Any]) -> str:
    filt = data.get("filter") or {}
    rows = data.get("failures") or []
    body = "".join(
        "<tr>"
        f"<td>{_esc(r.get('seq'))}</td>"
        f"<td><code>{_esc(r.get('kind'))}</code></td>"
        f"<td>{_esc(r.get('source'))}</td>"
        f"<td>{_esc(r.get('name'))}</td>"
        f"<td><code>{_esc(r.get('call_id'))}</code></td>"
        f"<td>{_esc(r.get('is_error'))}</td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox failures — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox failures</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">matched={_esc(data.get("matched"))}</span>
<span class="pill">tool_errors={_esc(data.get("tool_errors"))}</span>
<span class="pill">kind_errors={_esc(data.get("kind_errors"))}</span></p>
<p>session {_esc(data.get("session_id"))} · returned {_esc(data.get("returned"))}/
{_esc(data.get("matched"))} · limit={_esc(filt.get("limit"))}</p>
<table>
<thead><tr><th>#</th><th>Kind</th><th>Source</th><th>Name</th><th>call_id</th><th>is_error</th></tr></thead>
<tbody>
{body or "<tr><td colspan='6' class='muted'>(no failures)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_failures(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    limit: int = 0,
) -> dict[str, Any]:
    data = build_failures(journal, limit=limit)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
