"""Tail session events.jsonl for operators (inspection only)."""

from __future__ import annotations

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


def watch_session(
    journal: SessionJournal,
    *,
    poll_sec: float = 0.5,
    max_events: int = 0,
    once: bool = False,
) -> Iterator[dict[str, Any]]:
    """Yield parsed events as they appear. once=True yields backlog then stops."""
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
            yield {
                "ok": True,
                "ready": False,
                "seq": row.get("seq"),
                "kind": row.get("kind"),
                "event_hash": row.get("event_hash"),
                "payload": row.get("payload") or {},
                "honesty": "watch is a live tail of observed JSONL — not PASS.",
            }
            emitted += 1
            if max_events and emitted >= max_events:
                return
        if once:
            return
        time.sleep(max(0.05, float(poll_sec)))
