"""Recent events window — observation only, never PASS."""

from __future__ import annotations

import fnmatch
import json
import time
from collections import deque
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal


def build_recent(
    journal: SessionJournal,
    *,
    limit: int = 20,
    kind: str = "",
    hash_chars: int = 16,
) -> dict[str, Any]:
    """Return the last N matching events (newest last). Not a readiness grade."""
    lim = int(limit) if int(limit) > 0 else 20
    pat = (kind or "").strip()
    matched_total = 0
    total = 0
    buf: deque[dict[str, Any]] = deque(maxlen=lim)
    hc = int(hash_chars)
    for e in journal.iter_events():
        total += 1
        if pat and not (e.kind == pat or fnmatch.fnmatch(e.kind, pat)):
            continue
        matched_total += 1
        digest = e.event_hash if hc <= 0 else e.event_hash[:hc]
        buf.append(
            {
                "seq": e.seq,
                "ts": e.ts,
                "kind": e.kind,
                "payload": e.payload,
                "event_hash": digest,
            }
        )
    rows = list(buf)
    return {
        "schema": "dup.blackbox.recent/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "total_events": total,
        "matched": matched_total,
        "returned": len(rows),
        "filter": {"kind": pat or None, "limit": lim},
        "events": rows,
        "honesty": (
            "Recent lists the last N observed journal events (filter optional). "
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


def render_html(data: dict[str, Any]) -> str:
    filt = data.get("filter") or {}
    rows = data.get("events") or []
    body = "".join(
        "<tr>"
        f"<td>{_esc(r.get('seq'))}</td>"
        f"<td>{_esc(r.get('kind'))}</td>"
        f"<td><code>{_esc(r.get('event_hash'))}</code></td>"
        f"<td><code>{_esc(json.dumps(r.get('payload') or {}, ensure_ascii=False)[:200])}</code></td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox recent — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
</style></head><body>
<h1>DUP BlackBox recent</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} · ready=false ·
session {_esc(data.get("session_id"))} · returned {_esc(data.get("returned"))}/
{_esc(data.get("matched"))} matched · total {_esc(data.get("total_events"))} ·
kind={_esc(filt.get("kind"))} limit={_esc(filt.get("limit"))}</p>
<table>
<thead><tr><th>#</th><th>Kind</th><th>Hash</th><th>Payload (truncated)</th></tr></thead>
<tbody>
{body or "<tr><td colspan='4' class='muted'>(no events)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_recent(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    limit: int = 20,
    kind: str = "",
) -> dict[str, Any]:
    data = build_recent(journal, limit=limit, kind=kind, hash_chars=0)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
