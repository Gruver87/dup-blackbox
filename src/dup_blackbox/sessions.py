"""Local session inventory listing — never PASS / never ready."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from dup_blackbox.journal import META_NAME, SessionJournal
from dup_blackbox.seal import SEAL_NAME


def list_sessions(
    sessions_root: Path,
    *,
    status: str = "",
    limit: int = 0,
    deep: bool = False,
) -> dict[str, Any]:
    """
    List session directories under a root.

    deep=True adds chain tip/events/sealed/notes (still ready=false).
    """
    root = sessions_root.resolve()
    want = (status or "").strip().lower()
    items: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    if root.is_dir():
        for child in sorted(root.iterdir(), reverse=True):
            if not child.is_dir() or child.name.endswith(".sqlite3"):
                continue
            meta_path = child / META_NAME
            if not meta_path.is_file():
                continue
            try:
                journal = SessionJournal.open(child)
                meta = journal.read_meta()
            except Exception as exc:  # noqa: BLE001
                errors.append({"path": str(child), "error": str(exc)})
                continue
            st = str(meta.get("status") or "")
            if want and st.lower() != want:
                continue
            row: dict[str, Any] = {
                "path": str(child),
                "session_id": meta.get("session_id") or child.name,
                "status": st,
                "label": meta.get("label") or "",
                "agent": meta.get("agent") or "",
                "created_utc": meta.get("created_utc"),
                "sealed": (child / SEAL_NAME).is_file(),
            }
            if deep:
                try:
                    chain = journal.verify_chain()
                    notes = gaps = claims = 0
                    for e in journal.iter_events():
                        if e.kind == "operator.note":
                            notes += 1
                        elif e.kind == "capture.gap":
                            gaps += 1
                        elif e.kind == "claim.assert":
                            claims += 1
                    row.update(
                        {
                            "events": chain.get("events"),
                            "tip_hash": chain.get("tip_hash"),
                            "chain_ok": True,
                            "notes": notes,
                            "gaps": gaps,
                            "claims": claims,
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    row["chain_ok"] = False
                    row["chain_error"] = str(exc)
            items.append(row)
            if limit and len(items) >= int(limit):
                break

    return {
        "ok": len(errors) == 0,
        "ready": False,
        "root": str(root),
        "count": len(items),
        "sessions": items,
        "errors": errors,
        "honesty": (
            "Session list is a local inventory. "
            "ok=true means listed paths opened — not PASS / not soak / not readiness."
        ),
    }
