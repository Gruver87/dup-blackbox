"""Session seal — SHA-256 manifest of observed files. Not C2PA / not authentic."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import SealError
from dup_blackbox.holes import build_hole_map
from dup_blackbox.journal import SessionJournal, sha256_hex

SEAL_NAME = "seal.json"
HOLES_NAME = "hole_map.json"


def _file_digest(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {"name": path.name, "bytes": len(data), "sha256": sha256_hex(data)}


def seal_session(journal: SessionJournal) -> dict[str, Any]:
    """Write seal.json + hole_map.json. Refuses if chain broken."""
    chain = journal.verify_chain()
    holes = build_hole_map(journal)
    (journal.root / HOLES_NAME).write_text(
        json.dumps(holes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    # Integrity core is events + hole map. session.json is mutable metadata (status fields).
    assets = []
    for name in ("events.jsonl", HOLES_NAME):
        p = journal.root / name
        if not p.is_file():
            raise SealError(f"missing {name}")
        assets.append(_file_digest(p))
    seal = {
        "schema": "dup.blackbox.seal/1",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "session_id": journal.read_meta().get("session_id"),
        "tip_hash": chain["tip_hash"],
        "events": chain["events"],
        "assets": assets,
        "residual_count": holes["residual_count"],
        "rail_counts": holes["rail_counts"],
        "honesty": (
            "Seal binds events.jsonl + hole_map.json digests only. "
            "Not PASS, not soak, not authentic, not C2PA. "
            "ready is never implied by seal presence."
        ),
        "ready": False,
    }
    seal_hash = sha256_hex(
        json.dumps(
            {k: seal[k] for k in ("schema", "session_id", "tip_hash", "events", "assets")},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    seal["seal_sha256"] = seal_hash
    (journal.root / SEAL_NAME).write_text(json.dumps(seal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Do not append to events.jsonl after hashing it — that would invalidate the seal.
    meta = journal.read_meta()
    meta["status"] = "sealed"
    meta["seal_sha256"] = seal_hash
    meta["sealed_utc"] = seal["created_utc"]
    meta["residual_count"] = holes["residual_count"]
    journal.write_meta(meta)
    # Manifest is inventory beside the seal (not a seal asset) — write after status=sealed.
    from dup_blackbox.manifest import write_manifest

    man = write_manifest(journal, journal.root / "manifest.json")
    seal["manifest"] = {
        "path": man.get("written"),
        "schema": man.get("schema"),
        "ready": False,
    }
    return seal


def verify_session(journal: SessionJournal) -> dict[str, Any]:
    """Verify chain + seal asset digests. Never returns ready=true."""
    chain = journal.verify_chain()
    seal_path = journal.root / SEAL_NAME
    if not seal_path.is_file():
        raise SealError("seal.json missing — run seal first")
    try:
        seal = json.loads(seal_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SealError(f"unreadable seal.json: {exc}") from exc
    mismatches: list[dict[str, Any]] = []
    for asset in seal.get("assets") or []:
        name = str(asset.get("name") or "")
        path = journal.root / name
        if not path.is_file():
            mismatches.append({"name": name, "error": "missing"})
            continue
        got = _file_digest(path)
        if got["sha256"] != asset.get("sha256") or got["bytes"] != asset.get("bytes"):
            mismatches.append({"name": name, "expected": asset, "got": got})
    ok = not mismatches and chain["ok"]
    holes = build_hole_map(journal)
    return {
        "ok": ok,
        "chain": chain,
        "seal_sha256": seal.get("seal_sha256"),
        "mismatches": mismatches,
        "residual_count": holes["residual_count"],
        "ready": False,
        "honesty": (
            "ok=true means digests matched at verify time — "
            "not PASS, not soak, not authentic, not readiness."
        ),
    }
