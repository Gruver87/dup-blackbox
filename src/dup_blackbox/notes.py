"""Operator notes on the journal — never readiness / never PASS."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError
from dup_blackbox.journal import SessionJournal, digest_payload

_FORBIDDEN = re.compile(
    r"\b(PASS|soak(?:ed)?|authentic|mainnet[- ]?ready|ready\s*[=:]\s*true)\b",
    re.IGNORECASE,
)


class NoteError(BlackBoxError):
    """Refused operator note (empty or banned vocabulary)."""


def append_note(journal: SessionJournal, text: str, *, tag: str = "") -> dict[str, Any]:
    """Record operator.note. Forbidden vocabulary → hard refuse (no event written)."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise NoteError("refuse: empty note")
    if _FORBIDDEN.search(cleaned):
        raise NoteError(
            "refuse: note text uses banned readiness vocabulary "
            "(PASS / soak / authentic / mainnet-ready / ready=true) — "
            "BlackBox never certifies readiness"
        )
    tag_clean = (tag or "").strip()
    if tag_clean and _FORBIDDEN.search(tag_clean):
        raise NoteError("refuse: note tag uses banned readiness vocabulary")
    payload: dict[str, Any] = {
        "text": cleaned,
        "text_digest": digest_payload(cleaned),
        "ready": False,
        "honesty": "operator.note is annotation only — not verification / not PASS.",
    }
    if tag_clean:
        payload["tag"] = tag_clean
    ev = journal.append("operator.note", payload)
    return {
        "ok": True,
        "seq": ev.seq,
        "event_hash": ev.event_hash,
        "kind": "operator.note",
        "tag": tag_clean or None,
        "ready": False,
        "honesty": payload["honesty"],
    }


def list_notes(
    journal: SessionJournal,
    *,
    tag: str = "",
    limit: int = 0,
) -> dict[str, Any]:
    """List operator.note events. Annotation inventory only — not PASS."""
    want_tag = (tag or "").strip()
    rows: list[dict[str, Any]] = []
    matched = 0
    for e in journal.iter_events():
        if e.kind != "operator.note":
            continue
        payload = e.payload if isinstance(e.payload, dict) else {}
        note_tag = str(payload.get("tag") or "").strip()
        if want_tag and note_tag != want_tag:
            continue
        matched += 1
        if limit and len(rows) >= int(limit):
            continue
        rows.append(
            {
                "seq": e.seq,
                "ts": e.ts,
                "tag": note_tag or None,
                "text": payload.get("text"),
                "text_digest": payload.get("text_digest"),
                "event_hash": e.event_hash,
            }
        )
    return {
        "schema": "dup.blackbox.notes/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "matched": matched,
        "returned": len(rows),
        "filter": {"tag": want_tag or None, "limit": limit or None},
        "notes": rows,
        "honesty": (
            "Notes listing is annotation inventory only. "
            "Not PASS / not soak / not authentic / not verification."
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
    """Minimal HTML notes list — honesty banner first; never paints PASS."""
    filt = data.get("filter") or {}
    rows = data.get("notes") or []
    body_rows = "".join(
        "<tr>"
        f"<td>{_esc(r.get('seq'))}</td>"
        f"<td>{_esc(r.get('tag'))}</td>"
        f"<td>{_esc(r.get('text'))}</td>"
        f"<td><code>{_esc(str(r.get('event_hash') or '')[:16])}…</code></td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox notes — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
</style></head><body>
<h1>DUP BlackBox notes</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span>ready=false</span> · session {_esc(data.get("session_id"))} ·
returned {_esc(data.get("returned"))}/{_esc(data.get("matched"))} ·
tag={_esc(filt.get("tag"))} limit={_esc(filt.get("limit"))}</p>
<table>
<thead><tr><th>#</th><th>Tag</th><th>Text</th><th>Hash</th></tr></thead>
<tbody>
{body_rows or "<tr><td colspan='4' class='muted'>(no notes)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_notes(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    tag: str = "",
    limit: int = 0,
) -> dict[str, Any]:
    """Build notes listing and write JSON or HTML beside the session."""
    data = list_notes(journal, tag=tag, limit=limit)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
