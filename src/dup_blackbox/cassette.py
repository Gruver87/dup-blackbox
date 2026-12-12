"""Cassette export/import for offline inspection (not live replay of side effects)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError, SessionError
from dup_blackbox.journal import EVENTS_NAME, META_NAME, SessionJournal, sha256_hex


def _build_cassette(journal: SessionJournal) -> dict[str, Any]:
    chain = journal.verify_chain()
    meta = journal.read_meta()
    events = [e.to_dict() for e in journal.iter_events()]
    return {
        "schema": "dup.blackbox.cassette/1",
        "exported_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "session_id": meta.get("session_id"),
        "meta": meta,
        "tip_hash": chain["tip_hash"],
        "events": events,
        "ready": False,
        "honesty": (
            "Cassette is a frozen observation export. "
            "Import rebuilds a journal for inspection — not a live MCP replay. "
            "Not PASS / not soak."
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


def render_html(cassette: dict[str, Any]) -> str:
    """Minimal HTML cassette view — honesty banner first; never paints PASS.

    HTML is inspection-only — cassette-import requires JSON schema.
    """
    meta = cassette.get("meta") or {}
    events = cassette.get("events") or []
    rows = "".join(
        "<tr>"
        f"<td>{_esc(e.get('seq'))}</td>"
        f"<td>{_esc(e.get('kind'))}</td>"
        f"<td><code>{_esc(str(e.get('event_hash') or '')[:16])}…</code></td>"
        "</tr>"
        for e in events
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox cassette — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox cassette</h1>
<div class="banner">{_esc(cassette.get("honesty"))}</div>
<p class="muted">exported {_esc(cassette.get("exported_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">events={_esc(len(events))}</span>
<span class="pill">status={_esc(meta.get("status"))}</span></p>
<p>session {_esc(cassette.get("session_id"))} · tip=<code>{_esc(str(cassette.get("tip_hash") or "")[:24])}…</code></p>
<p class="muted">HTML is inspection-only — import requires cassette.json</p>
<table>
<thead><tr><th>#</th><th>Kind</th><th>Hash</th></tr></thead>
<tbody>
{rows or "<tr><td colspan='3' class='muted'>(no events)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def export_cassette(journal: SessionJournal, dest: Path, *, fmt: str = "json") -> dict[str, Any]:
    """Write a portable cassette JSON (importable) or HTML inspection view."""
    cassette = _build_cassette(journal)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        text = render_html(cassette)
        dest.write_text(text, encoding="utf-8")
        return {
            "ok": True,
            "path": str(dest),
            "written": str(dest),
            "format": "html",
            "events": len(cassette["events"]),
            "sha256": sha256_hex(text.encode("utf-8")),
            "ready": False,
            "honesty": cassette["honesty"] + " HTML is inspection-only — not importable.",
        }
    raw = json.dumps(cassette, ensure_ascii=False, indent=2) + "\n"
    dest.write_text(raw, encoding="utf-8")
    return {
        "ok": True,
        "path": str(dest),
        "written": str(dest),
        "format": "json",
        "events": len(cassette["events"]),
        "sha256": sha256_hex(raw.encode("utf-8")),
        "ready": False,
        "honesty": cassette["honesty"],
    }


def import_cassette(path: Path, dest_root: Path) -> SessionJournal:
    """Materialize a cassette into a new session directory (inspection only)."""
    path = Path(path)
    if path.suffix.lower() in {".html", ".htm"}:
        raise BlackBoxError(
            "refuse: HTML cassette is inspection-only — import requires cassette.json"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BlackBoxError(f"unreadable cassette: {exc}") from exc
    if data.get("schema") != "dup.blackbox.cassette/1":
        raise BlackBoxError("refuse: unknown cassette schema")
    events = data.get("events") or []
    if not isinstance(events, list) or not events:
        raise BlackBoxError("refuse: cassette has no events")

    dest_root = dest_root.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    sid = str(data.get("session_id") or path.stem) + "-import"
    root = dest_root / sid
    if root.exists():
        raise SessionError(f"import target exists: {root}")
    root.mkdir(parents=False)

    meta = dict(data.get("meta") or {})
    meta["status"] = "imported"
    meta["imported_from"] = str(path)
    meta["honesty"] = "Imported cassette — inspection only, not live replay / not PASS."
    (root / META_NAME).write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (root / EVENTS_NAME).open("w", encoding="utf-8") as fh:
        for row in events:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    journal = SessionJournal.open(root)
    journal.verify_chain()  # fail-closed if cassette chain broken
    return journal
