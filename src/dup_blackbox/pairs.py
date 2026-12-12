"""Tool call/result pairing inventory — observation only, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal


def build_pairs(journal: SessionJournal) -> dict[str, Any]:
    """Match mcp.tools.call ↔ mcp.tools.result by call_id.

    Unmatched calls/results are listed — inventory of capture holes, not a grade.
    """
    calls: dict[str, dict[str, Any]] = {}
    results: dict[str, dict[str, Any]] = {}
    orphan_results: list[dict[str, Any]] = []
    duplicate_calls = 0
    duplicate_results = 0

    for e in journal.iter_events():
        payload = e.payload if isinstance(e.payload, dict) else {}
        cid = str(payload.get("call_id") or "").strip()
        if e.kind == "mcp.tools.call":
            if not cid:
                continue
            if cid in calls:
                duplicate_calls += 1
            calls[cid] = {
                "call_id": cid,
                "seq": e.seq,
                "ts": e.ts,
                "name": payload.get("name"),
                "event_hash": e.event_hash,
            }
        elif e.kind == "mcp.tools.result":
            if not cid:
                continue
            if cid in results:
                duplicate_results += 1
            row = {
                "call_id": cid,
                "seq": e.seq,
                "ts": e.ts,
                "name": payload.get("name"),
                "is_error": bool(payload.get("is_error")),
                "event_hash": e.event_hash,
            }
            results[cid] = row
            if cid not in calls:
                orphan_results.append(row)

    paired: list[dict[str, Any]] = []
    unmatched_calls: list[dict[str, Any]] = []
    for cid, call in calls.items():
        res = results.get(cid)
        if res is None:
            unmatched_calls.append(call)
            continue
        paired.append(
            {
                "call_id": cid,
                "name": call.get("name") or res.get("name"),
                "call_seq": call.get("seq"),
                "result_seq": res.get("seq"),
                "is_error": res.get("is_error"),
            }
        )

    return {
        "schema": "dup.blackbox.pairs/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "calls": len(calls),
        "results": len(results),
        "paired": len(paired),
        "unmatched_calls": len(unmatched_calls),
        "orphan_results": len(orphan_results),
        "duplicate_calls": duplicate_calls,
        "duplicate_results": duplicate_results,
        "pairs": paired,
        "unmatched": unmatched_calls,
        "orphans": orphan_results,
        "honesty": (
            "Pairs inventories mcp.tools.call/result by call_id. "
            "Unmatched/orphan rows mark capture gaps — never PASS / not soak / not authentic."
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
    unmatched = data.get("unmatched") or []
    orphans = data.get("orphans") or []
    pairs = data.get("pairs") or []
    u_rows = "".join(
        "<tr>"
        f"<td><code>{_esc(r.get('call_id'))}</code></td>"
        f"<td>{_esc(r.get('name'))}</td>"
        f"<td>{_esc(r.get('seq'))}</td>"
        "</tr>"
        for r in unmatched
    )
    o_rows = "".join(
        "<tr>"
        f"<td><code>{_esc(r.get('call_id'))}</code></td>"
        f"<td>{_esc(r.get('name'))}</td>"
        f"<td>{_esc(r.get('seq'))}</td>"
        f"<td>{_esc(r.get('is_error'))}</td>"
        "</tr>"
        for r in orphans
    )
    p_rows = "".join(
        "<tr>"
        f"<td><code>{_esc(r.get('call_id'))}</code></td>"
        f"<td>{_esc(r.get('name'))}</td>"
        f"<td>{_esc(r.get('call_seq'))}→{_esc(r.get('result_seq'))}</td>"
        f"<td>{_esc(r.get('is_error'))}</td>"
        "</tr>"
        for r in pairs[:100]
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox pairs — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:0.6rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.35rem 0.5rem;text-align:left;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox pairs</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">paired={_esc(data.get("paired"))}</span>
<span class="pill">unmatched_calls={_esc(data.get("unmatched_calls"))}</span>
<span class="pill">orphan_results={_esc(data.get("orphan_results"))}</span></p>
<p>session {_esc(data.get("session_id"))} · calls={_esc(data.get("calls"))} ·
results={_esc(data.get("results"))}</p>
<h2>unmatched calls</h2>
<table><thead><tr><th>call_id</th><th>name</th><th>seq</th></tr></thead>
<tbody>{u_rows or "<tr><td colspan='3' class='muted'>(none)</td></tr>"}</tbody></table>
<h2>orphan results</h2>
<table><thead><tr><th>call_id</th><th>name</th><th>seq</th><th>is_error</th></tr></thead>
<tbody>{o_rows or "<tr><td colspan='4' class='muted'>(none)</td></tr>"}</tbody></table>
<h2>paired (first 100)</h2>
<table><thead><tr><th>call_id</th><th>name</th><th>seqs</th><th>is_error</th></tr></thead>
<tbody>{p_rows or "<tr><td colspan='4' class='muted'>(none)</td></tr>"}</tbody></table>
</body></html>
"""


def write_pairs(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    data = build_pairs(journal)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
