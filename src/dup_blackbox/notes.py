"""Operator notes on the journal — never readiness / never PASS."""

from __future__ import annotations

import re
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
