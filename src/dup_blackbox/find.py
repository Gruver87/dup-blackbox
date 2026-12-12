"""Lookup events by call_id — observation only, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError
from dup_blackbox.journal import SessionJournal


class FindError(BlackBoxError):
    """Refused find (empty call_id)."""


def build_find(journal: SessionJournal, call_id: str) -> dict[str, Any]:
    """Collect journal events whose payload.call_id matches.

    Shows pairing status for that id — inventory lookup, not a grade.
    """
    cid = (call_id or "").strip()
    if not cid:
        raise FindError("refuse: empty call_id")

    events: list[dict[str, Any]] = []
    calls = 0
    results = 0
    errors = 0
    other = 0
    for e in journal.iter_events():
        payload = e.payload if isinstance(e.payload, dict) else {}
        if str(payload.get("call_id") or "").strip() != cid:
            continue
        row = {
            "seq": e.seq,
            "ts": e.ts,
            "kind": e.kind,
            "name": payload.get("name"),
            "is_error": bool(payload.get("is_error"))
            if e.kind == "mcp.tools.result"
            else None,
            "event_hash": e.event_hash,
        }
        events.append(row)
        if e.kind == "mcp.tools.call":
            calls += 1
        elif e.kind == "mcp.tools.result":
            results += 1
            if bool(payload.get("is_error")):
                errors += 1
        else:
            other += 1

    if calls >= 1 and results >= 1:
        pair_status = "paired"
    elif calls >= 1 and results == 0:
        pair_status = "unmatched_call"
    elif calls == 0 and results >= 1:
        pair_status = "orphan_result"
    elif events:
        pair_status = "other_only"
    else:
        pair_status = "not_found"

    return {
        "schema": "dup.blackbox.find/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "call_id": cid,
        "matched": len(events),
        "calls": calls,
        "results": results,
        "errors": errors,
        "other": other,
        "pair_status": pair_status,
        "found": len(events) > 0,
        "events": events,
        "honesty": (
            "Find lists journal events for one call_id and reports pair_status. "
            "Lookup only — not PASS / not soak / not authentic."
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
    rows = data.get("events") or []
    body = "".join(
        "<tr>"
        f"<td>{_esc(r.get('seq'))}</td>"
        f"<td><code>{_esc(r.get('kind'))}</code></td>"
        f"<td>{_esc(r.get('name'))}</td>"
        f"<td>{_esc(r.get('is_error'))}</td>"
        f"<td><code>{_esc(str(r.get('event_hash') or '')[:16])}</code></td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox find — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox find</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">call_id={_esc(data.get("call_id"))}</span>
<span class="pill">pair_status={_esc(data.get("pair_status"))}</span>
<span class="pill">matched={_esc(data.get("matched"))}</span></p>
<p>session {_esc(data.get("session_id"))} · calls={_esc(data.get("calls"))} ·
results={_esc(data.get("results"))} · errors={_esc(data.get("errors"))}</p>
<table>
<thead><tr><th>#</th><th>Kind</th><th>Name</th><th>is_error</th><th>Hash</th></tr></thead>
<tbody>
{body or "<tr><td colspan='5' class='muted'>(not found)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_find(
    journal: SessionJournal,
    dest: Path,
    call_id: str,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    data = build_find(journal, call_id)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
