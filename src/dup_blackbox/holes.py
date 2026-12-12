"""Hole map for a session — unavailable ≠ satisfied; never paints PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal


def build_hole_map(journal: SessionJournal) -> dict[str, Any]:
    """Derive proves / does_not_prove / still_attackable from observed events."""
    events = list(journal.iter_events())
    kinds = [e.kind for e in events]
    tool_calls = [e for e in events if e.kind == "mcp.tools.call"]
    tool_results = [e for e in events if e.kind == "mcp.tools.result"]
    errors = [e for e in events if e.kind.endswith(".error") or e.kind == "mcp.tools.error"]
    claims = [e for e in events if e.kind == "claim.assert"]
    gaps = [e for e in events if e.kind == "capture.gap"]

    proves: list[str] = []
    does_not: list[str] = []
    still: list[dict[str, str]] = []
    rails: dict[str, dict[str, str]] = {}

    # Rail: chain observed
    try:
        chain = journal.verify_chain()
        rails["hash_chain"] = {
            "status": "satisfied",
            "detail": f"events={chain['events']} tip={chain['tip_hash'][:12]}…",
        }
        proves.append(f"Hash chain verified for {chain['events']} event(s)")
    except Exception as exc:  # noqa: BLE001 — surface as hole, caller may re-raise
        rails["hash_chain"] = {"status": "contradicted", "detail": str(exc)}
        does_not.append("Hash chain integrity")
        still.append(
            {
                "id": "RAS-CHAIN",
                "severity": "high",
                "adversary_can": "Tamper or truncate the journal without detection if chain is broken",
                "because": str(exc),
            }
        )

    # Rail: session closed
    if "session.close" in kinds:
        rails["session_closed"] = {"status": "satisfied", "detail": "session.close observed"}
        proves.append("Session close event observed")
    else:
        rails["session_closed"] = {"status": "unavailable", "detail": "no session.close yet"}
        does_not.append("Clean session close")
        still.append(
            {
                "id": "RAS-OPEN",
                "severity": "medium",
                "adversary_can": "Argue the recording was truncated mid-flight",
                "because": "session.close not observed",
            }
        )

    # Rail: tool call/result pairing
    call_ids = {str((e.payload or {}).get("call_id") or "") for e in tool_calls}
    result_ids = {str((e.payload or {}).get("call_id") or "") for e in tool_results}
    call_ids.discard("")
    result_ids.discard("")
    unpaired = sorted(call_ids - result_ids)
    if tool_calls and not unpaired:
        rails["tool_pairing"] = {
            "status": "satisfied",
            "detail": f"paired={len(call_ids)}",
        }
        proves.append(f"All {len(call_ids)} tool call(s) have result events")
    elif not tool_calls:
        rails["tool_pairing"] = {
            "status": "unavailable",
            "detail": "no mcp.tools.call events",
        }
        does_not.append("Any MCP tool observation")
        still.append(
            {
                "id": "RAS-NO-TOOLS",
                "severity": "medium",
                "adversary_can": "Claim tools ran outside the recorder",
                "because": "no mcp.tools.call events in journal",
            }
        )
    else:
        rails["tool_pairing"] = {
            "status": "contradicted",
            "detail": f"unpaired_calls={len(unpaired)}",
        }
        does_not.append("Complete tool call/result pairing")
        still.append(
            {
                "id": "RAS-UNPAIRED",
                "severity": "high",
                "adversary_can": "Hide failing or silent tool outcomes",
                "because": f"unpaired call_ids={unpaired[:8]}",
            }
        )

    # Rail: capture gaps
    if gaps:
        rails["capture_continuity"] = {
            "status": "contradicted",
            "detail": f"gaps={len(gaps)}",
        }
        does_not.append("Continuous capture")
        still.append(
            {
                "id": "RAS-GAP",
                "severity": "high",
                "adversary_can": "Act in unobserved intervals",
                "because": f"{len(gaps)} capture.gap event(s)",
            }
        )
    else:
        rails["capture_continuity"] = {
            "status": "unavailable" if not tool_calls else "satisfied",
            "detail": "no capture.gap events (absence ≠ proof of full coverage)",
        }
        if tool_calls:
            proves.append("No explicit capture.gap events recorded")
        else:
            does_not.append("Proof of continuous capture")

    # Rail: errors observed
    if errors:
        rails["errors_visible"] = {
            "status": "satisfied",
            "detail": f"error_events={len(errors)}",
        }
        proves.append(f"{len(errors)} error event(s) recorded (visible failures)")
    else:
        rails["errors_visible"] = {
            "status": "unavailable",
            "detail": "no error events — not evidence that nothing failed",
        }
        does_not.append("Visibility into failures (none recorded)")

    # Claims without seal/verify are residual
    for c in claims:
        text = str((c.payload or {}).get("text") or (c.payload or {}).get("claim") or "")
        still.append(
            {
                "id": "RAS-CLAIM",
                "severity": "high",
                "adversary_can": f"Assert {text!r} without sealed evidence binding",
                "because": "claim.assert is operator speech, not a verified rail",
            }
        )
        does_not.append(f"Verified claim: {text[:80]}" if text else "Verified operator claim")

    residual = still
    counts = {
        "satisfied": sum(1 for r in rails.values() if r["status"] == "satisfied"),
        "contradicted": sum(1 for r in rails.values() if r["status"] == "contradicted"),
        "unavailable": sum(1 for r in rails.values() if r["status"] == "unavailable"),
    }
    meta = journal.read_meta()
    return {
        "schema": "dup.blackbox.hole_map/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "session_id": meta.get("session_id"),
        "path": str(journal.root),
        "proves": proves,
        "does_not_prove": does_not,
        "rails": rails,
        "still_attackable": residual,
        "residual_count": len(residual),
        "rail_counts": counts,
        "honesty": "Hole map ≠ PASS / ≠ soak / ≠ authentic. unavailable ≠ satisfied.",
        "ready": False,
        "ready_reason": "BlackBox never emits ready=true — seal/verify only observes bytes.",
    }


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_html(holes: dict[str, Any]) -> str:
    """Minimal HTML hole map — honesty banner first; never paints PASS."""
    rails = holes.get("rails") or {}
    rail_rows = "".join(
        "<tr>"
        f"<td>{_esc(name)}</td>"
        f"<td class=\"st-{_esc((rail or {}).get('status'))}\">{_esc((rail or {}).get('status'))}</td>"
        f"<td>{_esc((rail or {}).get('detail'))}</td>"
        "</tr>"
        for name, rail in sorted(rails.items())
    )
    ras_rows = "".join(
        "<div class=\"ras\">"
        f"<b>{_esc(r.get('severity'))} · {_esc(r.get('id'))}</b>"
        f"<div>{_esc(r.get('adversary_can'))}</div>"
        f"<div class=\"muted\">{_esc(r.get('because'))}</div>"
        "</div>"
        for r in (holes.get("still_attackable") or [])
    )
    proves = "".join(f"<li>{_esc(p)}</li>" for p in (holes.get("proves") or []))
    does_not = "".join(f"<li>{_esc(p)}</li>" for p in (holes.get("does_not_prove") or []))
    counts = holes.get("rail_counts") or {}
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox hole map — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
.st-satisfied{{color:#67e8f9;}}.st-contradicted{{color:#f07178;}}.st-unavailable{{color:#8b9bb0;}}
.ras{{background:#101820;border:1px solid #2c3a4a;border-radius:8px;padding:0.55rem 0.7rem;margin:0.35rem 0;}}
.muted{{color:#8b9bb0;}}
ul{{padding-left:1.2rem;}}
</style></head><body>
<h1>DUP BlackBox hole map</h1>
<div class="banner">{_esc(holes.get("honesty"))}</div>
<p class="muted">generated {_esc(holes.get("generated_utc"))} · ready=false ·
session {_esc(holes.get("session_id"))} · residual={_esc(holes.get("residual_count"))} ·
sat={_esc(counts.get("satisfied"))} cont={_esc(counts.get("contradicted"))} unav={_esc(counts.get("unavailable"))}</p>
<h2>Rails</h2>
<table>
<thead><tr><th>Rail</th><th>Status</th><th>Detail</th></tr></thead>
<tbody>
{rail_rows or "<tr><td colspan='3' class='muted'>(no rails)</td></tr>"}
</tbody>
</table>
<h2>proves</h2>
<ul>{proves or "<li class='muted'>(none)</li>"}</ul>
<h2>does_not_prove</h2>
<ul>{does_not or "<li class='muted'>(none)</li>"}</ul>
<h2>still_attackable</h2>
{ras_rows or "<p class='muted'>(none)</p>"}
</body></html>
"""


def write_holes(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    """Build hole map and write JSON or HTML beside the session."""
    data = build_hole_map(journal)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
