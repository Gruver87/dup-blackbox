"""Session event timeline — inspection only, never PASS."""

from __future__ import annotations

import fnmatch
from typing import Any

from dup_blackbox.journal import SessionJournal


def build_timeline(
    journal: SessionJournal,
    *,
    kind: str = "",
    limit: int = 0,
    since_seq: int = 0,
    hash_chars: int = 16,
) -> dict[str, Any]:
    """
    List journal events with optional kind filter (exact or fnmatch) and limit.

    hash_chars: truncate event_hash for display (0 = full 64-hex).
    ready always false. Timeline is observation order — not a readiness grade.
    """
    pat = (kind or "").strip()
    rows: list[dict[str, Any]] = []
    matched = 0
    total = 0
    hc = int(hash_chars)
    for e in journal.iter_events():
        total += 1
        if since_seq and e.seq <= int(since_seq):
            continue
        if pat and not (e.kind == pat or fnmatch.fnmatch(e.kind, pat)):
            continue
        matched += 1
        if limit and len(rows) >= int(limit):
            continue
        digest = e.event_hash if hc <= 0 else e.event_hash[:hc]
        rows.append(
            {
                "seq": e.seq,
                "ts": e.ts,
                "kind": e.kind,
                "payload": e.payload,
                "event_hash": digest,
            }
        )

    return {
        "ok": True,
        "ready": False,
        "session_id": journal.read_meta().get("session_id"),
        "path": str(journal.root),
        "total_events": total,
        "matched": matched,
        "returned": len(rows),
        "filter": {"kind": pat or None, "limit": limit or None, "since_seq": since_seq or None},
        "events": rows,
        "honesty": (
            "Timeline lists observed journal events. "
            "Not PASS / not soak / not authentic / not readiness."
        ),
    }
