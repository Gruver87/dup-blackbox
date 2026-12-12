"""Tail session events.jsonl for operators (inspection only)."""

from __future__ import annotations

import fnmatch
import json
import time
from pathlib import Path
from typing import Any, Iterator

from dup_blackbox.errors import SessionError
from dup_blackbox.journal import EVENTS_NAME, SessionJournal


def iter_new_lines(path: Path, *, from_offset: int = 0) -> tuple[list[str], int]:
    """Read new complete lines from offset. Returns (lines, new_offset)."""
    if not path.is_file():
        return [], from_offset
    data = path.read_bytes()
    if from_offset > len(data):
        from_offset = 0
    chunk = data[from_offset:]
    if not chunk:
        return [], from_offset
    text = chunk.decode("utf-8", errors="replace")
    # Keep incomplete trailing line buffered by not advancing past last newline.
    if not text.endswith("\n"):
        last_nl = text.rfind("\n")
        if last_nl < 0:
            return [], from_offset
        text = text[: last_nl + 1]
        chunk = chunk[: last_nl + 1]
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return lines, from_offset + len(chunk)


def _kind_match(kind: str, pattern: str) -> bool:
    pat = (pattern or "").strip()
    if not pat:
        return True
    name = str(kind or "")
    return name == pat or fnmatch.fnmatch(name, pat)


def watch_session(
    journal: SessionJournal,
    *,
    poll_sec: float = 0.5,
    max_events: int = 0,
    once: bool = False,
    kind: str = "",
    since_seq: int = 0,
) -> Iterator[dict[str, Any]]:
    """Yield parsed events as they appear. once=True yields backlog then stops.

    kind: exact or fnmatch filter (same semantics as timeline).
    since_seq: only emit events with seq > since_seq.
    max_events counts matched/emitted rows, not raw lines.
    """
    path = journal.root / EVENTS_NAME
    if not path.is_file():
        raise SessionError(f"missing {EVENTS_NAME}")
    offset = 0 if once else path.stat().st_size
    emitted = 0
    while True:
        lines, offset = iter_new_lines(path, from_offset=offset)
        for line in lines:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            seq = int(row.get("seq") or 0)
            if since_seq and seq <= int(since_seq):
                continue
            if not _kind_match(str(row.get("kind") or ""), kind):
                continue
            yield {
                "ok": True,
                "ready": False,
                "seq": row.get("seq"),
                "kind": row.get("kind"),
                "event_hash": row.get("event_hash"),
                "payload": row.get("payload") or {},
                "filter": {
                    "kind": (kind or "").strip() or None,
                    "since_seq": int(since_seq) or None,
                },
                "honesty": "watch is a live tail of observed JSONL — not PASS.",
            }
            emitted += 1
            if max_events and emitted >= max_events:
                return
        if once:
            return
        time.sleep(max(0.05, float(poll_sec)))
