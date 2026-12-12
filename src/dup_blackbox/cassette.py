"""Cassette export/import for offline inspection (not live replay of side effects)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError, SessionError
from dup_blackbox.journal import EVENTS_NAME, META_NAME, SessionJournal, sha256_hex


def export_cassette(journal: SessionJournal, dest: Path) -> dict[str, Any]:
    """Write a portable cassette JSON (events + meta digests)."""
    chain = journal.verify_chain()
    meta = journal.read_meta()
    events = [e.to_dict() for e in journal.iter_events()]
    cassette = {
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
    dest = dest.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(cassette, ensure_ascii=False, indent=2) + "\n"
    dest.write_text(raw, encoding="utf-8")
    return {
        "ok": True,
        "path": str(dest),
        "events": len(events),
        "sha256": sha256_hex(raw.encode("utf-8")),
        "ready": False,
        "honesty": cassette["honesty"],
    }


def import_cassette(path: Path, dest_root: Path) -> SessionJournal:
    """Materialize a cassette into a new session directory (inspection only)."""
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
