"""Duplicate call_id inventory — capture anomaly list, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal


def build_dupes(journal: SessionJournal, *, limit: int = 0) -> dict[str, Any]:
    """List call_ids that appear more than once as call and/or result.

    Complements pairs (counts only). Observation of reuse/collisions — not a grade.
    """
    call_seqs: dict[str, list[int]] = {}
    result_seqs: dict[str, list[int]] = {}
    names: dict[str, str] = {}

    for e in journal.iter_events():
        payload = e.payload if isinstance(e.payload, dict) else {}
        cid = str(payload.get("call_id") or "").strip()
        if not cid:
            continue
        if e.kind == "mcp.tools.call":
            call_seqs.setdefault(cid, []).append(e.seq)
            if cid not in names and payload.get("name"):
                names[cid] = str(payload.get("name"))
        elif e.kind == "mcp.tools.result":
            result_seqs.setdefault(cid, []).append(e.seq)
            if cid not in names and payload.get("name"):
                names[cid] = str(payload.get("name"))

    rows: list[dict[str, Any]] = []
    all_ids = set(call_seqs) | set(result_seqs)
    for cid in sorted(all_ids):
        cseqs = call_seqs.get(cid) or []
        rseqs = result_seqs.get(cid) or []
        if len(cseqs) <= 1 and len(rseqs) <= 1:
            continue
        rows.append(
            {
                "call_id": cid,
                "name": names.get(cid),
                "call_count": len(cseqs),
                "result_count": len(rseqs),
                "call_seqs": cseqs,
                "result_seqs": rseqs,
                "duplicate_calls": len(cseqs) > 1,
                "duplicate_results": len(rseqs) > 1,
            }
        )

    rows.sort(
        key=lambda r: (
            -(int(r["call_count"]) + int(r["result_count"])),
            str(r["call_id"]),
        )
    )
    matched = len(rows)
    if limit and limit > 0:
        rows = rows[: int(limit)]

    return {
        "schema": "dup.blackbox.dupes/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "matched": matched,
        "returned": len(rows),
        "filter": {"limit": limit or None},
        "dupes": rows,
        "honesty": (
            "Dupes lists call_ids reused as multiple mcp.tools.call and/or result. "
            "Capture anomaly inventory — not PASS / not soak / not authentic."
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
    rows = data.get("dupes") or []
    body = "".join(
        "<tr>"
        f"<td><code>{_esc(r.get('call_id'))}</code></td>"
        f"<td>{_esc(r.get('name'))}</td>"
        f"<td>{_esc(r.get('call_count'))}</td>"
        f"<td>{_esc(r.get('result_count'))}</td>"
        f"<td><code>{_esc(r.get('call_seqs'))}</code></td>"
        f"<td><code>{_esc(r.get('result_seqs'))}</code></td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox dupes — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox dupes</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">matched={_esc(data.get("matched"))}</span>
<span class="pill">returned={_esc(data.get("returned"))}</span></p>
<p>session {_esc(data.get("session_id"))}</p>
<table>
<thead><tr><th>call_id</th><th>name</th><th>calls</th><th>results</th><th>call_seqs</th><th>result_seqs</th></tr></thead>
<tbody>
{body or "<tr><td colspan='6' class='muted'>(no duplicate call_ids)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_dupes(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    limit: int = 0,
) -> dict[str, Any]:
    data = build_dupes(journal, limit=limit)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
