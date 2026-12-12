"""Tail session events.jsonl for operators (inspection only)."""

from __future__ import annotations

import fnmatch
import json
import time
from pathlib import Path
from typing import Any, Iterator

from dup_blackbox.errors import BlackBoxError, SessionError
from dup_blackbox.journal import EVENTS_NAME, SessionJournal


def iter_new_lines(path: Path, *, from_offset: int = 0) -> tuple[list[str], int]:
    """Read new complete lines from offset. Returns (lines, new_offset)."""
    if not path.is_file():
        return [], from_offset
    data = path.read_bytes()
    if from_offset > len(data):
        from_offset = 0
    chunk = data[from_offset:]
    if not chunk:
        return [], from_offset
    text = chunk.decode("utf-8", errors="replace")
    # Keep incomplete trailing line buffered by not advancing past last newline.
    if not text.endswith("\n"):
        last_nl = text.rfind("\n")
        if last_nl < 0:
            return [], from_offset
        text = text[: last_nl + 1]
        chunk = chunk[: last_nl + 1]
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return lines, from_offset + len(chunk)


def _kind_match(kind: str, pattern: str) -> bool:
    pat = (pattern or "").strip()
    if not pat:
        return True
    name = str(kind or "")
    return name == pat or fnmatch.fnmatch(name, pat)


def watch_session(
    journal: SessionJournal,
    *,
    poll_sec: float = 0.5,
    max_events: int = 0,
    once: bool = False,
    kind: str = "",
    since_seq: int = 0,
) -> Iterator[dict[str, Any]]:
    """Yield parsed events as they appear. once=True yields backlog then stops.

    kind: exact or fnmatch filter (same semantics as timeline).
    since_seq: only emit events with seq > since_seq.
    max_events counts matched/emitted rows, not raw lines.
    """
    path = journal.root / EVENTS_NAME
    if not path.is_file():
        raise SessionError(f"missing {EVENTS_NAME}")
    offset = 0 if once else path.stat().st_size
    emitted = 0
    while True:
        lines, offset = iter_new_lines(path, from_offset=offset)
        for line in lines:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            seq = int(row.get("seq") or 0)
            if since_seq and seq <= int(since_seq):
                continue
            if not _kind_match(str(row.get("kind") or ""), kind):
                continue
            yield {
                "ok": True,
                "ready": False,
                "seq": row.get("seq"),
                "kind": row.get("kind"),
                "event_hash": row.get("event_hash"),
                "payload": row.get("payload") or {},
                "filter": {
                    "kind": (kind or "").strip() or None,
                    "since_seq": int(since_seq) or None,
                },
                "honesty": "watch is a live tail of observed JSONL — not PASS.",
            }
            emitted += 1
            if max_events and emitted >= max_events:
                return
        if once:
            return
        time.sleep(max(0.05, float(poll_sec)))


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_watch_snapshot(
    journal: SessionJournal,
    *,
    kind: str = "",
    since_seq: int = 0,
    max_events: int = 0,
) -> dict[str, Any]:
    """Collect a finite watch backlog (--once semantics). Snapshot ≠ PASS."""
    rows = list(
        watch_session(
            journal,
            once=True,
            kind=kind,
            since_seq=since_seq,
            max_events=max_events,
        )
    )
    meta = journal.read_meta()
    return {
        "schema": "dup.blackbox.watch/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": meta.get("session_id"),
        "path": str(journal.root),
        "filter": {
            "kind": (kind or "").strip() or None,
            "since_seq": int(since_seq) or None,
            "max_events": int(max_events) or None,
            "once": True,
        },
        "emitted": len(rows),
        "events": [
            {
                "seq": r.get("seq"),
                "kind": r.get("kind"),
                "event_hash": r.get("event_hash"),
            }
            for r in rows
        ],
        "honesty": (
            "Watch snapshot is a finite JSONL backlog (--once). "
            "Live infinite tail cannot be written as a complete report. "
            "Snapshot ≠ PASS / ≠ soak / ≠ authentic."
        ),
    }


def render_watch_html(data: dict[str, Any]) -> str:
    """Minimal HTML watch snapshot — honesty banner first; never paints PASS."""
    rows = "".join(
        "<tr>"
        f"<td>{_esc(e.get('seq'))}</td>"
        f"<td>{_esc(e.get('kind'))}</td>"
        f"<td><code>{_esc(str(e.get('event_hash') or '')[:24])}…</code></td>"
        "</tr>"
        for e in (data.get("events") or [])
    )
    filt = data.get("filter") or {}
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox watch — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox watch snapshot</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">emitted={_esc(data.get("emitted"))}</span>
<span class="pill">once=true</span>
<span class="pill">kind={_esc(filt.get("kind") or "*")}</span></p>
<p class="muted"><code>{_esc(data.get("path"))}</code></p>
<table>
<thead><tr><th>#</th><th>kind</th><th>hash</th></tr></thead>
<tbody>
{rows or "<tr><td colspan='3' class='muted'>(none)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_watch_snapshot(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    kind: str = "",
    since_seq: int = 0,
    max_events: int = 0,
) -> dict[str, Any]:
    """Build finite watch snapshot and write JSON/HTML. Never a live infinite tail."""
    data = build_watch_snapshot(
        journal, kind=kind, since_seq=since_seq, max_events=max_events
    )
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_watch_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data


def require_finite_watch_write(*, once: bool, max_events: int) -> None:
    """Refuse incomplete live-tail exports."""
    if once or int(max_events or 0) > 0:
        return
    raise BlackBoxError(
        "refuse: watch --html/--out requires --once or --max-events (finite snapshot only)"
    )
