"""Session prune — dry-run by default. Soft retention, never silent delete of sealed."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError
from dup_blackbox.seal import SEAL_NAME

INDEX_NAME = "index.sqlite3"


def _session_age_days(meta: dict[str, Any], path: Path) -> float:
    created = meta.get("created_utc") or meta.get("sealed_utc")
    if isinstance(created, str) and created:
        try:
            # Accept Zulu timestamps written by BlackBox.
            ts = time.strptime(created.replace("Z", ""), "%Y-%m-%dT%H:%M:%S")
            age = time.time() - time.mktime(ts)
            return max(0.0, age / 86400.0)
        except ValueError:
            pass
    mtime = path.stat().st_mtime
    return max(0.0, (time.time() - mtime) / 86400.0)


def plan_prune(
    sessions_root: Path,
    *,
    older_than_days: float,
    include_sealed: bool = False,
) -> dict[str, Any]:
    root = sessions_root.resolve()
    candidates: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    if not root.is_dir():
        return {
            "ok": True,
            "ready": False,
            "dry_run": True,
            "candidates": [],
            "skipped": [],
            "honesty": "No sessions root — nothing to prune.",
        }
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        if child.name == INDEX_NAME or child.name.endswith(".sqlite3"):
            continue
        meta_path = child / "session.json"
        if not meta_path.is_file():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            skipped.append({"path": str(child), "reason": "unreadable session.json"})
            continue
        status = str(meta.get("status") or "")
        sealed = (child / SEAL_NAME).is_file() or status == "sealed"
        age = _session_age_days(meta, child)
        if age < older_than_days:
            skipped.append({"path": str(child), "reason": f"age_days={age:.2f} < {older_than_days}"})
            continue
        if sealed and not include_sealed:
            skipped.append({"path": str(child), "reason": "sealed (pass --include-sealed to consider)"})
            continue
        if status == "recording":
            skipped.append({"path": str(child), "reason": "status=recording"})
            continue
        candidates.append(
            {
                "path": str(child),
                "session_id": meta.get("session_id") or child.name,
                "status": status,
                "sealed": sealed,
                "age_days": round(age, 3),
            }
        )
    return {
        "ok": True,
        "ready": False,
        "older_than_days": older_than_days,
        "include_sealed": include_sealed,
        "candidates": candidates,
        "skipped": skipped,
        "honesty": (
            "Prune plan only — dry-run by default. "
            "Deleting sessions is irreversible local cleanup, never PASS."
        ),
    }


def apply_prune(plan: dict[str, Any], *, confirm: bool) -> dict[str, Any]:
    if not confirm:
        raise BlackBoxError("refuse: prune apply requires --confirm (dry-run is default)")
    deleted: list[str] = []
    errors: list[dict[str, str]] = []
    for row in plan.get("candidates") or []:
        path = Path(str(row.get("path") or ""))
        try:
            if not path.is_dir():
                errors.append({"path": str(path), "error": "missing"})
                continue
            shutil.rmtree(path)
            deleted.append(str(path))
        except OSError as exc:
            errors.append({"path": str(path), "error": str(exc)})
    return {
        "ok": len(errors) == 0,
        "ready": False,
        "deleted": deleted,
        "errors": errors,
        "honesty": "Prune applied locally. Deleted bytes are gone — not a readiness grade.",
    }
