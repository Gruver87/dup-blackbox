"""Manual event / tool recording helpers — observation only, never PASS."""

from __future__ import annotations

import json
from typing import Any

from dup_blackbox.errors import BlackBoxError
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.redact import digest_safe_payload


def append_event(
    journal: SessionJournal,
    kind: str,
    *,
    payload: dict[str, Any] | None = None,
    digest_of: Any | None = None,
) -> dict[str, Any]:
    """Append a raw journal event. Ready always false. Not a quality grade."""
    k = (kind or "").strip()
    if not k:
        raise BlackBoxError("refuse: event requires kind")
    body: dict[str, Any] = dict(payload or {})
    if digest_of is not None:
        body["digest"] = digest_payload(digest_of)
    ev = journal.append(k, body)
    return {
        "ok": True,
        "ready": False,
        "seq": ev.seq,
        "event_hash": ev.event_hash,
        "kind": ev.kind,
        "honesty": "Raw event appended to the hash chain — observation only, never PASS.",
    }


def record_tool(
    journal: SessionJournal,
    *,
    phase: str,
    name: str,
    call_id: str = "",
    arguments: Any | None = None,
    result: Any | None = None,
    is_error: bool = False,
) -> dict[str, Any]:
    """Record mcp.tools.call or mcp.tools.result with redacted digests."""
    tool = (name or "").strip()
    if not tool:
        raise BlackBoxError("refuse: tool requires name")
    ph = (phase or "").strip().lower()
    if ph not in ("call", "result"):
        raise BlackBoxError("refuse: tool phase must be call or result")
    cid = (call_id or "").strip() or f"c{journal.verify_chain()['events'] + 1}"
    if ph == "call":
        args_obj = {} if arguments is None else arguments
        if isinstance(args_obj, str):
            try:
                args_obj = json.loads(args_obj or "{}")
            except json.JSONDecodeError as exc:
                raise BlackBoxError(f"refuse: invalid arguments JSON: {exc}") from exc
        ev = journal.append(
            "mcp.tools.call",
            {
                "call_id": cid,
                "name": tool,
                "arguments_digest": digest_safe_payload(args_obj),
            },
        )
    else:
        res_obj = {} if result is None else result
        if isinstance(res_obj, str):
            try:
                res_obj = json.loads(res_obj or "{}")
            except json.JSONDecodeError as exc:
                raise BlackBoxError(f"refuse: invalid result JSON: {exc}") from exc
        ev = journal.append(
            "mcp.tools.result",
            {
                "call_id": cid,
                "name": tool,
                "is_error": bool(is_error),
                "result_digest": digest_safe_payload(res_obj),
            },
        )
    return {
        "ok": True,
        "ready": False,
        "seq": ev.seq,
        "call_id": cid,
        "phase": ph,
        "name": tool,
        "event_hash": ev.event_hash,
        "honesty": (
            "Tool call/result recorded with redacted digests — "
            "not PASS / not soak / not authentic."
        ),
    }
