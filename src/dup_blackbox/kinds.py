"""Event-kind histogram — inventory only, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal


def build_kinds(journal: SessionJournal, *, limit: int = 0) -> dict[str, Any]:
    """Count events by kind. Observation histogram — not a readiness grade."""
    counts: dict[str, int] = {}
    total = 0
    for e in journal.iter_events():
        total += 1
        counts[e.kind] = counts.get(e.kind, 0) + 1
    rows = [
        {"kind": kind, "count": count}
        for kind, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    if limit and limit > 0:
        rows = rows[: int(limit)]
    return {
        "schema": "dup.blackbox.kinds/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "total_events": total,
        "distinct_kinds": len(counts),
        "returned": len(rows),
        "filter": {"limit": limit or None},
        "kinds": rows,
        "honesty": (
            "Kinds histogram lists observed event kinds only. "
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
    rows = data.get("kinds") or []
    body = "".join(
        f"<tr><td><code>{_esc(r.get('kind'))}</code></td><td>{_esc(r.get('count'))}</td></tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox kinds — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
</style></head><body>
<h1>DUP BlackBox kinds</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} · ready=false ·
session {_esc(data.get("session_id"))} · total={_esc(data.get("total_events"))} ·
distinct={_esc(data.get("distinct_kinds"))} · returned={_esc(data.get("returned"))}</p>
<table>
<thead><tr><th>Kind</th><th>Count</th></tr></thead>
<tbody>
{body or "<tr><td colspan='2' class='muted'>(no events)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_kinds(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    limit: int = 0,
) -> dict[str, Any]:
    data = build_kinds(journal, limit=limit)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
