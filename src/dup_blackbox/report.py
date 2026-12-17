"""Operator session report — summary only, never ready/PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.claims import evaluate_readiness
from dup_blackbox.holes import build_hole_map
from dup_blackbox.journal import SessionJournal
from dup_blackbox.seal import SEAL_NAME, verify_session


def build_report(journal: SessionJournal) -> dict[str, Any]:
    """Assemble a portable session report. ready always false."""
    meta = journal.read_meta()
    chain = journal.verify_chain()
    holes = build_hole_map(journal)
    readiness = evaluate_readiness(journal)
    kinds: dict[str, int] = {}
    tools: dict[str, int] = {}
    for ev in journal.iter_events():
        kinds[ev.kind] = kinds.get(ev.kind, 0) + 1
        name = (ev.payload or {}).get("name")
        if name and ev.kind.startswith("mcp.tools."):
            tools[str(name)] = tools.get(str(name), 0) + 1

    verify: dict[str, Any] | None = None
    if (journal.root / SEAL_NAME).is_file():
        try:
            verify = verify_session(journal)
        except Exception as exc:  # noqa: BLE001
            verify = {"ok": False, "error": str(exc), "ready": False}

    return {
        "schema": "dup.blackbox.report/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session": {
            "path": str(journal.root),
            "session_id": meta.get("session_id"),
            "status": meta.get("status"),
            "label": meta.get("label"),
            "agent": meta.get("agent"),
        },
        "chain": {
            "events": chain.get("events"),
            "tip_hash": chain.get("tip_hash"),
        },
        "kinds": kinds,
        "tools": tools,
        "holes": {
            "residual_count": holes.get("residual_count"),
            "rail_counts": holes.get("rail_counts"),
            "still_attackable": holes.get("still_attackable"),
        },
        "readiness": readiness,
        "verify": verify,
        "honesty": (
            "Report is an operator summary of observed journal state. "
            "Not PASS / not soak / not authentic / not readiness certification."
        ),
    }


def render_html(report: dict[str, Any]) -> str:
    """Minimal HTML view — honesty banner first; never paints PASS."""
    sess = report.get("session") or {}
    holes = report.get("holes") or {}
    readiness = report.get("readiness") or {}
    ras = holes.get("still_attackable") or []
    ras_html = "".join(
        f"<li><b>{_esc(r.get('id'))}</b> [{_esc(r.get('severity'))}] "
        f"{_esc(r.get('adversary_can'))}</li>"
        for r in ras
    )
    kinds_json = json.dumps(report.get("kinds") or {}, indent=2)
    tools_json = json.dumps(report.get("tools") or {}, indent=2)
    events = (report.get("chain") or {}).get("events")
    residual = holes.get("residual_count")
    gaps = readiness.get("capture_gaps")
    verify = report.get("verify") or {}
    digest_label = (
        "MATCH"
        if verify.get("ok") is True
        else ("FAIL" if verify.get("ok") is False else "UNSEALED")
    )
    holes_label = (
        f"EMPTY (residual=0)"
        if residual == 0
        else f"residual={residual}"
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox report — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:1rem;margin:1rem 0;}}
.card{{border:1px solid #2c3a4a;border-radius:10px;padding:1rem;background:#18212b;}}
.card h2{{margin:0 0 0.5rem;font-size:1rem;}}
.loud{{font-size:1.25rem;font-weight:700;}}
pre{{background:#18212b;padding:1rem;border-radius:10px;overflow:auto;}}
li{{margin:0.35rem 0;}}
.muted{{color:#8b9bb0;}}
.ok{{color:#67e8f9;}}.bad{{color:#f07178;}}
@media (max-width:720px){{.grid{{grid-template-columns:1fr;}}}}
</style></head><body>
<h1>DUP BlackBox report</h1>
<div class="banner">{_esc(report.get("honesty"))}</div>
<p class="loud">sealed != complete — digests and hole map are peer fields</p>
<p class="muted">generated {_esc(report.get("generated_utc"))} · ready=false</p>
<div class="grid">
  <div class="card">
    <h2>Integrity (seal digests)</h2>
    <p class="loud {'ok' if verify.get('ok') is True else 'bad'}">{_esc(digest_label)}</p>
    <p class="muted">Bytes intact != coverage complete.</p>
  </div>
  <div class="card">
    <h2>Coverage (hole map)</h2>
    <p class="loud {'ok' if residual == 0 else 'bad'}">{_esc(holes_label)}</p>
    <p class="muted">capture_gaps={_esc(gaps)}</p>
  </div>
</div>
<p>session <b>{_esc(sess.get("session_id"))}</b> · status={_esc(sess.get("status"))} ·
events={_esc(events)}</p>
<h2>still_attackable</h2>
<ul>{ras_html or "<li class='muted'>(none listed)</li>"}</ul>
<h2>kinds</h2>
<pre>{_esc(kinds_json)}</pre>
<h2>tools</h2>
<pre>{_esc(tools_json)}</pre>
</body></html>
"""


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def write_report(journal: SessionJournal, dest: Path, *, fmt: str = "json") -> dict[str, Any]:
    report = build_report(journal)
    dest = dest.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(report), encoding="utf-8")
    else:
        dest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["path"] = str(dest)
    report["written"] = str(dest)
    report["format"] = fmt
    return report
