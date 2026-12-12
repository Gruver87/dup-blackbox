"""Claim gate — operator assertions never imply ready/PASS."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import ClaimError
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.seal import SEAL_NAME, verify_session

_FORBIDDEN = re.compile(
    r"\b(PASS|soak(?:ed)?|authentic|mainnet[- ]?ready|ready\s*[=:]\s*true)\b",
    re.IGNORECASE,
)


def assert_claim(journal: SessionJournal, text: str) -> dict[str, Any]:
    """Record claim.assert. Forbidden vocabulary → hard refuse (no event written)."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ClaimError("refuse: empty claim")
    if _FORBIDDEN.search(cleaned):
        raise ClaimError(
            "refuse: claim text uses banned readiness vocabulary "
            "(PASS / soak / authentic / mainnet-ready / ready=true) — "
            "BlackBox never certifies readiness"
        )
    ev = journal.append(
        "claim.assert",
        {"text": cleaned, "text_digest": digest_payload(cleaned), "ready": False},
    )
    return {
        "ok": True,
        "seq": ev.seq,
        "event_hash": ev.event_hash,
        "claim": cleaned,
        "ready": False,
        "honesty": "claim.assert is operator speech recorded in the journal — not verification.",
    }


def list_claims(
    journal: SessionJournal,
    *,
    limit: int = 0,
) -> dict[str, Any]:
    """List claim.assert events. Operator speech inventory — not verification / not PASS."""
    rows: list[dict[str, Any]] = []
    matched = 0
    for e in journal.iter_events():
        if e.kind != "claim.assert":
            continue
        payload = e.payload if isinstance(e.payload, dict) else {}
        matched += 1
        if limit and len(rows) >= int(limit):
            continue
        rows.append(
            {
                "seq": e.seq,
                "ts": e.ts,
                "text": payload.get("text"),
                "text_digest": payload.get("text_digest"),
                "event_hash": e.event_hash,
            }
        )
    return {
        "schema": "dup.blackbox.claims/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "matched": matched,
        "returned": len(rows),
        "filter": {"limit": limit or None},
        "claims": rows,
        "honesty": (
            "Claims listing is operator-speech inventory only. "
            "Not PASS / not soak / not authentic / not verification."
        ),
    }


def render_claims_html(data: dict[str, Any]) -> str:
    """Minimal HTML claims list — honesty banner first; never paints PASS."""
    filt = data.get("filter") or {}
    rows = data.get("claims") or []
    body_rows = "".join(
        "<tr>"
        f"<td>{_esc(r.get('seq'))}</td>"
        f"<td>{_esc(r.get('text'))}</td>"
        f"<td><code>{_esc(str(r.get('event_hash') or '')[:16])}…</code></td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox claims — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
</style></head><body>
<h1>DUP BlackBox claims</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span>ready=false</span> · session {_esc(data.get("session_id"))} ·
returned {_esc(data.get("returned"))}/{_esc(data.get("matched"))} ·
limit={_esc(filt.get("limit"))}</p>
<table>
<thead><tr><th>#</th><th>Text</th><th>Hash</th></tr></thead>
<tbody>
{body_rows or "<tr><td colspan='3' class='muted'>(no claims)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_claims(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
    limit: int = 0,
) -> dict[str, Any]:
    """Build claims listing and write JSON or HTML beside the session."""
    data = list_claims(journal, limit=limit)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_claims_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data


def evaluate_readiness(journal: SessionJournal) -> dict[str, Any]:
    """Always ready=false. Reports what would still be required for a human review."""
    seal_path = journal.root / SEAL_NAME
    sealed = seal_path.is_file()
    verify_ok = False
    verify_detail = "seal.json missing"
    if sealed:
        try:
            v = verify_session(journal)
            verify_ok = bool(v.get("ok"))
            verify_detail = v.get("honesty") or "verified digests"
        except Exception as exc:  # noqa: BLE001
            verify_detail = str(exc)

    events = list(journal.iter_events())
    claims = [e for e in events if e.kind == "claim.assert"]
    gaps = [e for e in events if e.kind == "capture.gap"]
    missing: list[str] = []
    if not sealed:
        missing.append("blackbox seal")
    if sealed and not verify_ok:
        missing.append("blackbox verify ok")
    if not claims:
        missing.append("at least one claim.assert (optional for humans; still ≠ ready)")
    if gaps:
        missing.append(f"resolve or explain {len(gaps)} capture.gap event(s)")

    meta = journal.read_meta()
    return {
        "schema": "dup.blackbox.readiness/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": meta.get("session_id"),
        "path": str(journal.root),
        "sealed": sealed,
        "verify_ok": verify_ok,
        "verify_detail": verify_detail,
        "claims": len(claims),
        "capture_gaps": len(gaps),
        "missing_for_human_review": missing,
        "honesty": (
            "evaluate_readiness always returns ready=false. "
            "Seal+verify only bind observed bytes — never mission PASS. "
            "capture.gap marks unobserved intervals — never paints green."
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


def render_readiness_html(data: dict[str, Any]) -> str:
    """Minimal HTML readiness snapshot — ready always false; never paints PASS."""
    missing = data.get("missing_for_human_review") or []
    missing_lis = "".join(f"<li>{_esc(m)}</li>" for m in missing)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox readiness — always false</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
.pill{{display:inline-block;padding:2px 10px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.4rem;}}
.muted{{color:#8b9bb0;}}
ul{{padding-left:1.2rem;}}
</style></head><body>
<h1>DUP BlackBox readiness</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p><span class="pill">ready=false</span>
<span class="pill">sealed={_esc(data.get("sealed"))}</span>
<span class="pill">verify_ok={_esc(data.get("verify_ok"))}</span>
<span class="pill">claims={_esc(data.get("claims"))}</span>
<span class="pill">capture_gaps={_esc(data.get("capture_gaps"))}</span></p>
<p class="muted">generated {_esc(data.get("generated_utc"))} · session {_esc(data.get("session_id"))}<br/>
<code>{_esc(data.get("path"))}</code></p>
<p class="muted">verify_detail: {_esc(data.get("verify_detail"))}</p>
<h2>missing_for_human_review</h2>
<ul>{missing_lis or "<li class='muted'>(none listed — still ready=false)</li>"}</ul>
</body></html>
"""


def write_readiness(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    """Build readiness snapshot and write JSON or HTML. ready always false."""
    data = evaluate_readiness(journal)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_readiness_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
