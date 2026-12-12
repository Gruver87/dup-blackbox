"""Session event timeline — inspection only, never PASS."""

from __future__ import annotations

import fnmatch
import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal


def build_timeline(
    journal: SessionJournal,
    *,
    kind: str = "",
    limit: int = 0,
    since_seq: int = 0,
    hash_chars: int = 16,
) -> dict[str, Any]:
    """
    List journal events with optional kind filter (exact or fnmatch) and limit.

    hash_chars: truncate event_hash for display (0 = full 64-hex).
    ready always false. Timeline is observation order — not a readiness grade.
    """
    pat = (kind or "").strip()
    rows: list[dict[str, Any]] = []
    matched = 0
    total = 0
    hc = int(hash_chars)
    for e in journal.iter_events():
        total += 1
        if since_seq and e.seq <= int(since_seq):
            continue
        if pat and not (e.kind == pat or fnmatch.fnmatch(e.kind, pat)):
            continue
        matched += 1
        if limit and len(rows) >= int(limit):
            continue
        digest = e.event_hash if hc <= 0 else e.event_hash[:hc]
        rows.append(
            {
                "seq": e.seq,
                "ts": e.ts,
                "kind": e.kind,
                "payload": e.payload,
                "event_hash": digest,
            }
        )

    return {
        "schema": "dup.blackbox.timeline/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "total_events": total,
        "matched": matched,
        "returned": len(rows),
        "filter": {"kind": pat or None, "limit": limit or None, "since_seq": since_seq or None},
        "events": rows,
        "honesty": (
            "Timeline lists observed journal events. "
            "Not PASS / not soak / not authentic / not readiness."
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


def render_html(timeline: dict[str, Any]) -> str:
    """Minimal HTML timeline — honesty banner first; never paints PASS."""
    filt = timeline.get("filter") or {}
    rows = timeline.get("events") or []
    body_rows = "".join(
        "<tr>"
        f"<td>{_esc(r.get('seq'))}</td>"
        f"<td>{_esc(r.get('kind'))}</td>"
        f"<td><code>{_esc(r.get('event_hash'))}</code></td>"
        f"<td><code>{_esc(json.dumps(r.get('payload') or {}, ensure_ascii=False)[:240])}</code></td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox timeline — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
</style></head><body>
<h1>DUP BlackBox timeline</h1>
<div class="banner">{_esc(timeline.get("honesty"))}</div>
<p class="muted">generated {_esc(timeline.get("generated_utc"))} · ready=false ·
session {_esc(timeline.get("session_id"))} ·
returned {_esc(timeline.get("returned"))}/{_esc(timeline.get("matched"))} matched ·
total {_esc(timeline.get("total_events"))} ·
kind={_esc(filt.get("kind"))} limit={_esc(filt.get("limit"))} since_seq={_esc(filt.get("since_seq"))}</p>
<table>
<thead><tr><th>#</th><th>Kind</th><th>Hash</th><th>Payload (truncated)</th></tr></thead>
<tbody>
{body_rows or "<tr><td colspan='4' class='muted'>(no events)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_timeline(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    kind: str = "",
    limit: int = 0,
    since_seq: int = 0,
) -> dict[str, Any]:
    """Build timeline and write JSON or HTML beside the session."""
    data = build_timeline(
        journal,
        kind=kind,
        limit=limit,
        since_seq=since_seq,
        hash_chars=0,
    )
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
