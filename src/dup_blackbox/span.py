"""Session event time span — observation only, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal


def build_span(journal: SessionJournal) -> dict[str, Any]:
    """First→last event wall-clock span. Inventory of observed time — not a grade."""
    first: dict[str, Any] | None = None
    last: dict[str, Any] | None = None
    events = 0
    for e in journal.iter_events():
        events += 1
        row = {
            "seq": e.seq,
            "ts": e.ts,
            "kind": e.kind,
            "event_hash": e.event_hash,
        }
        if first is None:
            first = row
        last = row

    duration: float | None = None
    if first is not None and last is not None:
        duration = float(last["ts"]) - float(first["ts"])
        if duration < 0:
            duration = 0.0

    return {
        "schema": "dup.blackbox.span/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "events": events,
        "first": first,
        "last": last,
        "duration_sec": duration,
        "empty": events == 0,
        "honesty": (
            "Span reports first→last observed event timestamps and duration. "
            "Wall-clock inventory only — not PASS / not soak / not authentic."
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


def _fmt_ts(ts: Any) -> str:
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(ts)))
    except (TypeError, ValueError, OSError):
        return str(ts)


def render_html(data: dict[str, Any]) -> str:
    first = data.get("first") or {}
    last = data.get("last") or {}
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox span — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox span</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">events={_esc(data.get("events"))}</span>
<span class="pill">duration_sec={_esc(data.get("duration_sec"))}</span>
<span class="pill">empty={_esc(data.get("empty"))}</span></p>
<p>session {_esc(data.get("session_id"))}</p>
<table>
<thead><tr><th></th><th>seq</th><th>utc</th><th>kind</th><th>hash</th></tr></thead>
<tbody>
<tr><td>first</td><td>{_esc(first.get("seq"))}</td>
<td>{_esc(_fmt_ts(first.get("ts")) if first else "")}</td>
<td><code>{_esc(first.get("kind"))}</code></td>
<td><code>{_esc(str(first.get("event_hash") or "")[:16])}</code></td></tr>
<tr><td>last</td><td>{_esc(last.get("seq"))}</td>
<td>{_esc(_fmt_ts(last.get("ts")) if last else "")}</td>
<td><code>{_esc(last.get("kind"))}</code></td>
<td><code>{_esc(str(last.get("event_hash") or "")[:16])}</code></td></tr>
</tbody>
</table>
</body></html>
"""


def write_span(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    data = build_span(journal)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
