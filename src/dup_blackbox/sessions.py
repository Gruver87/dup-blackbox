"""Local session inventory listing — never PASS / never ready."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError, SessionError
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
        "schema": "dup.blackbox.sessions/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": len(errors) == 0,
        "ready": False,
        "root": str(root),
        "count": len(items),
        "filter": {"status": want or None, "limit": limit or None, "deep": deep},
        "sessions": items,
        "errors": errors,
        "honesty": (
            "Session list is a local inventory. "
            "ok=true means listed paths opened — not PASS / not soak / not readiness."
        ),
    }


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_html(inventory: dict[str, Any]) -> str:
    """Minimal HTML session inventory — honesty banner first; never paints PASS."""
    filt = inventory.get("filter") or {}
    rows = inventory.get("sessions") or []
    deep = bool(filt.get("deep"))
    body_rows = "".join(
        "<tr>"
        f"<td>{_esc(r.get('session_id'))}</td>"
        f"<td>{_esc(r.get('status'))}</td>"
        f"<td>{_esc(r.get('sealed'))}</td>"
        f"<td>{_esc(r.get('label') or '-')}</td>"
        + (
            f"<td>{_esc(r.get('events'))}</td>"
            f"<td>{_esc(r.get('notes'))}</td>"
            f"<td>{_esc(r.get('gaps'))}</td>"
            if deep
            else ""
        )
        + f"<td><code>{_esc(r.get('path'))}</code></td>"
        "</tr>"
        for r in rows
    )
    extra_heads = "<th>events</th><th>notes</th><th>gaps</th>" if deep else ""
    colspan = 8 if deep else 5
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox sessions — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;font-size:0.75rem;}}
.muted{{color:#8b9bb0;}}
</style></head><body>
<h1>DUP BlackBox sessions</h1>
<div class="banner">{_esc(inventory.get("honesty"))}</div>
<p class="muted">generated {_esc(inventory.get("generated_utc"))} · ready=false ·
count {_esc(inventory.get("count"))} · root {_esc(inventory.get("root"))} ·
status={_esc(filt.get("status"))} limit={_esc(filt.get("limit"))} deep={_esc(deep)}</p>
<table>
<thead><tr><th>session_id</th><th>status</th><th>sealed</th><th>label</th>{extra_heads}<th>path</th></tr></thead>
<tbody>
{body_rows or f"<tr><td colspan='{colspan}' class='muted'>(no sessions)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_sessions(
    sessions_root: Path,
    dest: Path,
    *,
    fmt: str = "json",
    status: str = "",
    limit: int = 0,
    deep: bool = False,
) -> dict[str, Any]:
    """Build session inventory and write JSON or HTML."""
    data = list_sessions(sessions_root, status=status, limit=limit, deep=deep)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data


def delete_session(
    session_path: Path,
    sessions_root: Path,
    *,
    confirm: bool,
) -> dict[str, Any]:
    """
    Explicit operator delete of one session directory under sessions_root.

    Requires confirm=True. Path must resolve inside sessions_root (no escape).
    Removes bytes from disk immediately. Not PASS / not soak.
    """
    if not confirm:
        raise BlackBoxError(
            "refuse: session delete requires confirm=true (no silent delete)"
        )
    root = sessions_root.resolve()
    target = Path(session_path).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise SessionError(
            f"refuse: session path outside sessions_root: {target}"
        ) from exc
    if target == root:
        raise SessionError("refuse: cannot delete sessions_root itself")
    if not target.is_dir():
        raise SessionError(f"refuse: session directory missing: {target}")
    meta_path = target / META_NAME
    if not meta_path.is_file():
        raise SessionError(
            f"refuse: not a BlackBox session (missing {META_NAME}): {target}"
        )
    session_id = ""
    status = ""
    sealed = (target / SEAL_NAME).is_file()
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        session_id = str(meta.get("session_id") or "")
        status = str(meta.get("status") or "")
    except (OSError, json.JSONDecodeError, TypeError):
        pass
    shutil.rmtree(target)
    return {
        "ok": True,
        "ready": False,
        "deleted": str(target),
        "session_id": session_id,
        "status": status,
        "was_sealed": sealed,
        "honesty": (
            "Session directory removed from disk by explicit confirm. "
            "Gone bytes ≠ PASS / ≠ soak."
        ),
    }
