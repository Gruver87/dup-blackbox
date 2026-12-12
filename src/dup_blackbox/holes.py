"""Hole map for a session — unavailable ≠ satisfied; never paints PASS."""

from __future__ import annotations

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
    return {
        "schema": "dup.blackbox.hole_map/1",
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
