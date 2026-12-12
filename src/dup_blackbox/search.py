"""Journal text search — observation only, never PASS."""

from __future__ import annotations

import fnmatch
import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError
from dup_blackbox.journal import SessionJournal


class SearchError(BlackBoxError):
    """Refused search (empty query)."""


def build_search(
    journal: SessionJournal,
    query: str,
    *,
    kind: str = "",
    limit: int = 50,
    case_sensitive: bool = False,
) -> dict[str, Any]:
    """Substring search across event kind + payload JSON.

    On-demand lookup — not a readiness grade / not PASS.
    """
    q = (query or "").strip()
    if not q:
        raise SearchError("refuse: empty query")
    pat = (kind or "").strip()
    lim = int(limit) if int(limit) > 0 else 50
    needle = q if case_sensitive else q.lower()

    rows: list[dict[str, Any]] = []
    matched = 0
    scanned = 0
    for e in journal.iter_events():
        scanned += 1
        if pat and not (e.kind == pat or fnmatch.fnmatch(e.kind, pat)):
            continue
        try:
            payload_text = json.dumps(e.payload or {}, ensure_ascii=False, sort_keys=True)
        except TypeError:
            payload_text = repr(e.payload)
        hay_kind = e.kind if case_sensitive else e.kind.lower()
        hay_payload = payload_text if case_sensitive else payload_text.lower()
        if needle not in hay_kind and needle not in hay_payload:
            continue
        matched += 1
        if len(rows) >= lim:
            continue
        where = []
        if needle in hay_kind:
            where.append("kind")
        if needle in hay_payload:
            where.append("payload")
        rows.append(
            {
                "seq": e.seq,
                "ts": e.ts,
                "kind": e.kind,
                "where": where,
                "payload_preview": payload_text[:240],
                "event_hash": e.event_hash,
            }
        )

    return {
        "schema": "dup.blackbox.search/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "query": q,
        "scanned": scanned,
        "matched": matched,
        "returned": len(rows),
        "filter": {
            "kind": pat or None,
            "limit": lim,
            "case_sensitive": bool(case_sensitive),
        },
        "hits": rows,
        "honesty": (
            "Search is substring match over kind + payload JSON. "
            "On-demand observation — not PASS / not soak / not authentic."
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
    rows = data.get("hits") or []
    body = "".join(
        "<tr>"
        f"<td>{_esc(r.get('seq'))}</td>"
        f"<td><code>{_esc(r.get('kind'))}</code></td>"
        f"<td>{_esc(','.join(r.get('where') or []))}</td>"
        f"<td><code>{_esc(r.get('payload_preview'))}</code></td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox search — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox search</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">query={_esc(data.get("query"))}</span>
<span class="pill">matched={_esc(data.get("matched"))}</span>
<span class="pill">returned={_esc(data.get("returned"))}</span></p>
<p>session {_esc(data.get("session_id"))} · scanned={_esc(data.get("scanned"))} ·
kind={_esc(filt.get("kind"))} limit={_esc(filt.get("limit"))}</p>
<table>
<thead><tr><th>#</th><th>Kind</th><th>Where</th><th>Payload preview</th></tr></thead>
<tbody>
{body or "<tr><td colspan='4' class='muted'>(no hits)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_search(
    journal: SessionJournal,
    dest: Path,
    query: str,
    *,
    fmt: str = "json",
    kind: str = "",
    limit: int = 50,
    case_sensitive: bool = False,
) -> dict[str, Any]:
    data = build_search(
        journal, query, kind=kind, limit=limit, case_sensitive=case_sensitive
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
