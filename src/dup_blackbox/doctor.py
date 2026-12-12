"""Doctor inventory — never PASS / never soak."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dup_blackbox import __version__
from dup_blackbox.index import INDEX_NAME, default_index_path
from dup_blackbox.seal import SEAL_NAME


def run_doctor(*, sessions_root: Path, deep: bool = False) -> dict[str, Any]:
    root = sessions_root.resolve()
    data: dict[str, Any] = {
        "ok": True,
        "version": __version__,
        "default_sessions": str(root),
        "sessions_root_exists": root.is_dir(),
        "ready": False,
        "honesty": "Doctor is inventory only — not PASS / not soak.",
    }
    if not deep:
        return data

    sessions = 0
    sealed = 0
    recording = 0
    broken: list[dict[str, str]] = []
    if root.is_dir():
        for child in sorted(root.iterdir()):
            if not child.is_dir() or child.name.endswith(".sqlite3"):
                continue
            meta_path = child / "session.json"
            if not meta_path.is_file():
                continue
            sessions += 1
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                broken.append({"path": str(child), "error": str(exc)})
                continue
            status = str(meta.get("status") or "")
            if status == "recording":
                recording += 1
            if (child / SEAL_NAME).is_file() or status == "sealed":
                sealed += 1
            try:
                from dup_blackbox.journal import SessionJournal

                SessionJournal.open(child).verify_chain()
            except Exception as exc:  # noqa: BLE001
                broken.append({"path": str(child), "error": str(exc)})

    idx = default_index_path(root)
    data["deep"] = {
        "sessions": sessions,
        "sealed": sealed,
        "recording": recording,
        "broken_chains": broken,
        "index_present": idx.is_file(),
        "index_path": str(idx),
        "index_name": INDEX_NAME,
    }
    data["ok"] = len(broken) == 0
    data["honesty"] = (
        "Deep doctor inventories local sessions/index. "
        "ok=true means no broken chains found in scan — not product PASS / not soak."
    )
    return data
