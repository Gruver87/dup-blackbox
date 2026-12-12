"""Tool call→result latency inventory — observation only, never PASS / never soak."""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal


def build_latency(journal: SessionJournal, *, limit: int = 0) -> dict[str, Any]:
    """Compute wall-clock deltas for paired mcp.tools.call → result by call_id.

    Inventory of observed durations — not a soak claim / not a grade.
    """
    calls: dict[str, dict[str, Any]] = {}
    results: dict[str, dict[str, Any]] = {}

    for e in journal.iter_events():
        payload = e.payload if isinstance(e.payload, dict) else {}
        cid = str(payload.get("call_id") or "").strip()
        if not cid:
            continue
        if e.kind == "mcp.tools.call":
            # first call wins for latency (dupes listed elsewhere)
            if cid not in calls:
                calls[cid] = {
                    "call_id": cid,
                    "seq": e.seq,
                    "ts": e.ts,
                    "name": payload.get("name"),
                }
        elif e.kind == "mcp.tools.result":
            if cid not in results:
                results[cid] = {
                    "call_id": cid,
                    "seq": e.seq,
                    "ts": e.ts,
                    "name": payload.get("name"),
                    "is_error": bool(payload.get("is_error")),
                }

    rows: list[dict[str, Any]] = []
    for cid, call in calls.items():
        res = results.get(cid)
        if res is None:
            continue
        delta = float(res["ts"]) - float(call["ts"])
        if delta < 0:
            delta = 0.0
        rows.append(
            {
                "call_id": cid,
                "name": call.get("name") or res.get("name"),
                "call_seq": call.get("seq"),
                "result_seq": res.get("seq"),
                "duration_sec": delta,
                "is_error": res.get("is_error"),
            }
        )

    rows.sort(key=lambda r: (-float(r["duration_sec"]), str(r["call_id"])))
    durations = [float(r["duration_sec"]) for r in rows]
    summary: dict[str, Any]
    if durations:
        summary = {
            "count": len(durations),
            "min_sec": min(durations),
            "max_sec": max(durations),
            "mean_sec": float(statistics.fmean(durations)),
            "median_sec": float(statistics.median(durations)),
        }
    else:
        summary = {
            "count": 0,
            "min_sec": None,
            "max_sec": None,
            "mean_sec": None,
            "median_sec": None,
        }

    matched = len(rows)
    if limit and limit > 0:
        rows = rows[: int(limit)]

    return {
        "schema": "dup.blackbox.latency/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "matched": matched,
        "returned": len(rows),
        "filter": {"limit": limit or None},
        "summary": summary,
        "latencies": rows,
        "honesty": (
            "Latency lists call→result wall-clock deltas for paired call_ids. "
            "Observation only — not PASS / not soak / not authentic."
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
    summary = data.get("summary") or {}
    rows = data.get("latencies") or []
    body = "".join(
        "<tr>"
        f"<td><code>{_esc(r.get('call_id'))}</code></td>"
        f"<td>{_esc(r.get('name'))}</td>"
        f"<td>{_esc(r.get('call_seq'))}→{_esc(r.get('result_seq'))}</td>"
        f"<td>{_esc(r.get('duration_sec'))}</td>"
        f"<td>{_esc(r.get('is_error'))}</td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox latency — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox latency</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">matched={_esc(data.get("matched"))}</span>
<span class="pill">mean={_esc(summary.get("mean_sec"))}</span>
<span class="pill">median={_esc(summary.get("median_sec"))}</span>
<span class="pill">max={_esc(summary.get("max_sec"))}</span></p>
<p>session {_esc(data.get("session_id"))} · min={_esc(summary.get("min_sec"))}</p>
<table>
<thead><tr><th>call_id</th><th>name</th><th>seqs</th><th>duration_sec</th><th>is_error</th></tr></thead>
<tbody>
{body or "<tr><td colspan='5' class='muted'>(no paired latencies)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_latency(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    limit: int = 0,
) -> dict[str, Any]:
    data = build_latency(journal, limit=limit)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
