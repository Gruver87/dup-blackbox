"""Operator.note tag histogram — annotation inventory only, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal

_UNTAGGED = "(untagged)"


def build_tags(journal: SessionJournal, *, limit: int = 0) -> dict[str, Any]:
    """Count operator.note events by tag (including untagged).

    Distinct from `notes` listing. Annotation histogram — not a readiness grade.
    """
    counts: dict[str, int] = {}
    notes = 0
    tagged = 0
    untagged = 0
    for e in journal.iter_events():
        if e.kind != "operator.note":
            continue
        notes += 1
        payload = e.payload if isinstance(e.payload, dict) else {}
        tag = str(payload.get("tag") or "").strip()
        if tag:
            tagged += 1
            counts[tag] = counts.get(tag, 0) + 1
        else:
            untagged += 1
            counts[_UNTAGGED] = counts.get(_UNTAGGED, 0) + 1

    rows = [
        {"tag": tag, "count": count, "untagged": tag == _UNTAGGED}
        for tag, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    # distinct excludes the synthetic untagged bucket
    distinct = sum(1 for r in rows if not r["untagged"])
    if limit and limit > 0:
        rows = rows[: int(limit)]

    return {
        "schema": "dup.blackbox.tags/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "notes": notes,
        "tagged": tagged,
        "untagged": untagged,
        "distinct_tags": distinct,
        "returned": len(rows),
        "filter": {"limit": limit or None},
        "tags": rows,
        "honesty": (
            "Tags histogram counts operator.note tags (annotation only). "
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
    rows = data.get("tags") or []
    body = "".join(
        "<tr>"
        f"<td><code>{_esc(r.get('tag'))}</code></td>"
        f"<td>{_esc(r.get('count'))}</td>"
        f"<td>{_esc(r.get('untagged'))}</td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox tags — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox tags</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">notes={_esc(data.get("notes"))}</span>
<span class="pill">distinct_tags={_esc(data.get("distinct_tags"))}</span>
<span class="pill">untagged={_esc(data.get("untagged"))}</span></p>
<p>session {_esc(data.get("session_id"))} · returned {_esc(data.get("returned"))}</p>
<table>
<thead><tr><th>Tag</th><th>Count</th><th>untagged?</th></tr></thead>
<tbody>
{body or "<tr><td colspan='3' class='muted'>(no notes)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_tags(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    limit: int = 0,
) -> dict[str, Any]:
    data = build_tags(journal, limit=limit)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
