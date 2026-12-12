"""Invoked tool-name histogram — inventory only, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal


def build_invoked(journal: SessionJournal, *, limit: int = 0) -> dict[str, Any]:
    """Count mcp.tools.* events by tool name.

    Distinct from `blackbox tools` (stub catalog) and `kinds` (event-kind histogram).
    Observation only — not a readiness grade.
    """
    # name -> {calls, results, errors}
    stats: dict[str, dict[str, int]] = {}
    unnamed_calls = 0
    unnamed_results = 0
    total_tool_events = 0

    for e in journal.iter_events():
        if e.kind not in ("mcp.tools.call", "mcp.tools.result"):
            continue
        total_tool_events += 1
        payload = e.payload if isinstance(e.payload, dict) else {}
        name = str(payload.get("name") or "").strip()
        if not name:
            if e.kind == "mcp.tools.call":
                unnamed_calls += 1
            else:
                unnamed_results += 1
            continue
        row = stats.setdefault(name, {"calls": 0, "results": 0, "errors": 0})
        if e.kind == "mcp.tools.call":
            row["calls"] += 1
        else:
            row["results"] += 1
            if bool(payload.get("is_error")):
                row["errors"] += 1

    rows = [
        {
            "name": name,
            "calls": s["calls"],
            "results": s["results"],
            "errors": s["errors"],
            "total": s["calls"] + s["results"],
        }
        for name, s in sorted(
            stats.items(),
            key=lambda kv: (-(kv[1]["calls"] + kv[1]["results"]), kv[0]),
        )
    ]
    if limit and limit > 0:
        rows = rows[: int(limit)]

    return {
        "schema": "dup.blackbox.invoked/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "total_tool_events": total_tool_events,
        "distinct_tools": len(stats),
        "unnamed_calls": unnamed_calls,
        "unnamed_results": unnamed_results,
        "returned": len(rows),
        "filter": {"limit": limit or None},
        "invoked": rows,
        "honesty": (
            "Invoked lists observed mcp.tools.* names with call/result/error counts. "
            "Not the stub catalog (`tools`). Not PASS / not soak / not authentic."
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
    rows = data.get("invoked") or []
    body = "".join(
        "<tr>"
        f"<td><code>{_esc(r.get('name'))}</code></td>"
        f"<td>{_esc(r.get('calls'))}</td>"
        f"<td>{_esc(r.get('results'))}</td>"
        f"<td>{_esc(r.get('errors'))}</td>"
        f"<td>{_esc(r.get('total'))}</td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox invoked — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox invoked</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">distinct={_esc(data.get("distinct_tools"))}</span>
<span class="pill">tool_events={_esc(data.get("total_tool_events"))}</span>
<span class="pill">unnamed_calls={_esc(data.get("unnamed_calls"))}</span></p>
<p>session {_esc(data.get("session_id"))} · returned {_esc(data.get("returned"))}</p>
<table>
<thead><tr><th>Name</th><th>Calls</th><th>Results</th><th>Errors</th><th>Total</th></tr></thead>
<tbody>
{body or "<tr><td colspan='5' class='muted'>(no named tool events)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_invoked(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    limit: int = 0,
) -> dict[str, Any]:
    data = build_invoked(journal, limit=limit)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
