"""Session manifest — compact machine inventory. Never ready / never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal, sha256_hex
from dup_blackbox.seal import HOLES_NAME, SEAL_NAME

MANIFEST_SCHEMA = "dup.blackbox.manifest/1"

# Core paths we inventory (presence + size + digest). session.json is mutable meta.
_CORE_FILES = ("events.jsonl", "session.json", SEAL_NAME, HOLES_NAME)


def _file_row(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"name": path.name, "present": False}
    data = path.read_bytes()
    return {
        "name": path.name,
        "present": True,
        "bytes": len(data),
        "sha256": sha256_hex(data),
    }


def build_manifest(journal: SessionJournal) -> dict[str, Any]:
    """Compact inventory of a session directory. ready always false."""
    meta = journal.read_meta()
    chain_ok = True
    chain: dict[str, Any]
    try:
        chain = journal.verify_chain()
    except Exception as exc:  # noqa: BLE001 — surface break in inventory
        chain_ok = False
        chain = {"events": 0, "tip_hash": None, "error": str(exc)}

    files = [_file_row(journal.root / name) for name in _CORE_FILES]
    sealed = (journal.root / SEAL_NAME).is_file()
    packs = sorted(p.name for p in journal.root.parent.glob(f"{journal.root.name}*.bbpack.zip"))

    return {
        "schema": MANIFEST_SCHEMA,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": chain_ok,
        "ready": False,
        "session": {
            "path": str(journal.root.resolve()),
            "session_id": meta.get("session_id"),
            "status": meta.get("status"),
            "label": meta.get("label"),
            "agent": meta.get("agent"),
            "created_utc": meta.get("created_utc"),
        },
        "chain": {
            "ok": chain_ok,
            "events": chain.get("events"),
            "tip_hash": chain.get("tip_hash"),
            "error": chain.get("error"),
        },
        "sealed": sealed,
        "files": files,
        "sibling_packs": packs,
        "honesty": (
            "Manifest is a local inventory of observed session files. "
            "Not PASS / not soak / not authentic / not readiness certification."
        ),
    }


def write_manifest(journal: SessionJournal, out: Path | None = None) -> dict[str, Any]:
    """Build manifest and optionally write JSON beside the session."""
    data = build_manifest(journal)
    if out is not None:
        dest = Path(out)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        data["written"] = str(dest.resolve())
    return data
