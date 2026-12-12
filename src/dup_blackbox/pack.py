"""Pack/unpack sealed session directories as inspection zip artifacts.

Zip ≠ live MCP replay. Zip ≠ PASS / soak / authentic.
"""

from __future__ import annotations

import json
import time
import zipfile
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError, SessionError
from dup_blackbox.journal import EVENTS_NAME, META_NAME, SessionJournal, sha256_hex
from dup_blackbox.seal import SEAL_NAME, verify_session

# Integrity-relevant + optional operator artifacts.
INCLUDE_NAMES = (
    EVENTS_NAME,
    META_NAME,
    SEAL_NAME,
    "hole_map.json",
    "cassette.json",
    "report.json",
    "report.html",
)


def pack_session(journal: SessionJournal, dest: Path) -> dict[str, Any]:
    """Zip selected session files after chain+seal verify."""
    chain = journal.verify_chain()
    seal_path = journal.root / SEAL_NAME
    if not seal_path.is_file():
        raise BlackBoxError("refuse: pack requires seal.json — run blackbox seal first")
    verify = verify_session(journal)
    if not verify.get("ok"):
        raise BlackBoxError("refuse: pack requires verify ok=true")

    dest = dest.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise BlackBoxError(f"refuse: pack destination exists: {dest}")

    included: list[dict[str, Any]] = []
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in INCLUDE_NAMES:
            path = journal.root / name
            if not path.is_file():
                continue
            data = path.read_bytes()
            zf.writestr(name, data)
            included.append({"name": name, "bytes": len(data), "sha256": sha256_hex(data)})
        manifest = {
            "schema": "dup.blackbox.pack/1",
            "packed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "session_id": journal.read_meta().get("session_id"),
            "tip_hash": chain.get("tip_hash"),
            "seal_sha256": verify.get("seal_sha256"),
            "files": included,
            "ready": False,
            "honesty": (
                "Pack is a frozen inspection zip of observed session files. "
                "Unpack rebuilds a directory for offline review — not live MCP replay. "
                "Not PASS / not soak / not authentic."
            ),
        }
        zf.writestr("pack_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    raw = dest.read_bytes()
    return {
        "ok": True,
        "ready": False,
        "path": str(dest),
        "sha256": sha256_hex(raw),
        "files": len(included),
        "session_id": manifest["session_id"],
        "honesty": manifest["honesty"],
    }


def unpack_session(zip_path: Path, dest_root: Path) -> SessionJournal:
    """Extract pack zip into a new session directory and verify chain+seal."""
    zip_path = zip_path.resolve()
    if not zip_path.is_file():
        raise BlackBoxError(f"pack zip missing: {zip_path}")
    dest_root = dest_root.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        if EVENTS_NAME not in names or META_NAME not in names:
            raise BlackBoxError("refuse: pack missing events.jsonl or session.json")
        if "pack_manifest.json" in names:
            try:
                man = json.loads(zf.read("pack_manifest.json").decode("utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise BlackBoxError(f"unreadable pack_manifest.json: {exc}") from exc
            if man.get("schema") != "dup.blackbox.pack/1":
                raise BlackBoxError("refuse: unknown pack schema")
            sid = str(man.get("session_id") or zip_path.stem)
        else:
            sid = zip_path.stem
        root = dest_root / (sid + "-unpacked")
        if root.exists():
            raise SessionError(f"unpack target exists: {root}")
        root.mkdir(parents=False)
        for name in INCLUDE_NAMES:
            if name not in names:
                continue
            # Zip-slip guard: only basename members we allow.
            if "/" in name or "\\" in name or name.startswith(".."):
                raise BlackBoxError(f"refuse: unsafe zip member {name}")
            (root / name).write_bytes(zf.read(name))

    journal = SessionJournal.open(root)
    meta = journal.read_meta()
    meta["status"] = "unpacked"
    meta["unpacked_from"] = str(zip_path)
    meta["honesty"] = "Unpacked pack — inspection only, not live replay / not PASS."
    journal.write_meta(meta)
    journal.verify_chain()
    if (root / SEAL_NAME).is_file():
        v = verify_session(journal)
        if not v.get("ok"):
            raise BlackBoxError("refuse: unpacked seal verify failed")
    return journal
