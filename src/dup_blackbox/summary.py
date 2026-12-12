"""Session summary inventory — shallow counts only, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal
from dup_blackbox.seal import SEAL_NAME, verify_session


def build_summary(journal: SessionJournal) -> dict[str, Any]:
    """Count journal kinds + seal presence. Inventory only — not readiness grade."""
    meta = journal.read_meta()
    notes = 0
    gaps = 0
    claims = 0
    tools_call = 0
    tools_result = 0
    events = 0
    for e in journal.iter_events():
        events += 1
        if e.kind == "operator.note":
            notes += 1
        elif e.kind == "capture.gap":
            gaps += 1
        elif e.kind == "claim.assert":
            claims += 1
        elif e.kind == "mcp.tools.call":
            tools_call += 1
        elif e.kind == "mcp.tools.result":
            tools_result += 1

    sealed = (journal.root / SEAL_NAME).is_file()
    verify_ok: bool | None = None
    verify_detail = "seal.json missing"
    if sealed:
        try:
            v = verify_session(journal)
            verify_ok = bool(v.get("ok"))
            verify_detail = v.get("honesty") or "verified digests"
        except Exception as exc:  # noqa: BLE001 — summary must not crash
            verify_ok = False
            verify_detail = str(exc)

    return {
        "schema": "dup.blackbox.summary/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": meta.get("session_id"),
        "path": str(journal.root),
        "status": meta.get("status"),
        "label": meta.get("label"),
        "agent": meta.get("agent"),
        "sealed": sealed,
        "verify_ok": verify_ok,
        "verify_detail": verify_detail,
        "counts": {
            "events": events,
            "notes": notes,
            "gaps": gaps,
            "claims": claims,
            "tools_call": tools_call,
            "tools_result": tools_result,
        },
        "honesty": (
            "Summary is shallow inventory of observed journal kinds + seal presence. "
            "Not PASS / not soak / not authentic. verify_ok ≠ PASS."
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
    counts = data.get("counts") or {}
    rows = "".join(
        f"<tr><td>{_esc(k)}</td><td>{_esc(v)}</td></tr>" for k, v in sorted(counts.items())
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox summary — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox summary</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">status={_esc(data.get("status"))}</span>
<span class="pill">sealed={_esc(data.get("sealed"))}</span>
<span class="pill">verify_ok={_esc(data.get("verify_ok"))}</span></p>
<p>session {_esc(data.get("session_id"))} · label {_esc(data.get("label"))} · agent {_esc(data.get("agent"))}<br/>
<code class="muted">{_esc(data.get("path"))}</code></p>
<p class="muted">verify_detail: {_esc(data.get("verify_detail"))}</p>
<table>
<thead><tr><th>Count</th><th>Value</th></tr></thead>
<tbody>
{rows or "<tr><td colspan='2' class='muted'>(empty)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_summary(journal: SessionJournal, dest: Path, *, fmt: str = "json") -> dict[str, Any]:
    data = build_summary(journal)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
