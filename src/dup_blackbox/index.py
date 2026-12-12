"""SQLite secondary index over BlackBox sessions.

JSONL hash-chain remains the source of truth. The index is rebuildable,
never authoritative for seal/verify, and never implies ready/PASS.
"""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal

INDEX_NAME = "index.sqlite3"
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
  session_id TEXT PRIMARY KEY,
  path TEXT NOT NULL,
  status TEXT,
  label TEXT,
  agent TEXT,
  events INTEGER NOT NULL DEFAULT 0,
  tip_hash TEXT,
  indexed_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  session_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  ts REAL,
  kind TEXT NOT NULL,
  call_id TEXT,
  tool_name TEXT,
  event_hash TEXT,
  PRIMARY KEY (session_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind);
CREATE INDEX IF NOT EXISTS idx_events_tool ON events(tool_name);
CREATE INDEX IF NOT EXISTS idx_events_call ON events(call_id);
"""


def default_index_path(sessions_root: Path) -> Path:
    return sessions_root.resolve() / INDEX_NAME


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _upsert_journal(conn: sqlite3.Connection, journal: SessionJournal) -> tuple[str, int]:
    """Replace one session's rows. Returns (session_id, event_count)."""
    meta = journal.read_meta()
    chain = journal.verify_chain()
    sid = str(meta.get("session_id") or journal.root.name)
    conn.execute("DELETE FROM events WHERE session_id = ?", (sid,))
    conn.execute("DELETE FROM sessions WHERE session_id = ?", (sid,))
    conn.execute(
        "INSERT INTO sessions(session_id, path, status, label, agent, events, tip_hash, indexed_utc) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (
            sid,
            str(journal.root),
            meta.get("status"),
            meta.get("label"),
            meta.get("agent"),
            int(chain["events"]),
            chain.get("tip_hash"),
            time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        ),
    )
    event_rows = 0
    for ev in journal.iter_events():
        payload = ev.payload or {}
        conn.execute(
            "INSERT INTO events(session_id, seq, ts, kind, call_id, tool_name, event_hash) "
            "VALUES (?,?,?,?,?,?,?)",
            (
                sid,
                ev.seq,
                ev.ts,
                ev.kind,
                str(payload.get("call_id") or "") or None,
                str(payload.get("name") or "") or None,
                ev.event_hash,
            ),
        )
        event_rows += 1
    return sid, event_rows


def upsert_session(journal: SessionJournal, *, db_path: Path | None = None) -> dict[str, Any]:
    """Incrementally index one session into the parent sessions-root DB."""
    root = journal.root.parent
    path = (db_path or default_index_path(root)).resolve()
    conn = _connect(path)
    try:
        sid, event_rows = _upsert_journal(conn, journal)
        conn.commit()
    finally:
        conn.close()
    return {
        "ok": True,
        "ready": False,
        "mode": "upsert",
        "index": str(path),
        "session_id": sid,
        "events": event_rows,
        "honesty": (
            "Incremental SQLite upsert for one session. "
            "Cache only — seal/verify still bind events.jsonl. Never PASS."
        ),
    }


def rebuild_index(sessions_root: Path, *, db_path: Path | None = None) -> dict[str, Any]:
    """Scan session dirs and rebuild the SQLite index from JSONL."""
    root = sessions_root.resolve()
    path = (db_path or default_index_path(root)).resolve()
    if path.exists():
        path.unlink()
    conn = _connect(path)
    indexed = 0
    event_rows = 0
    errors: list[dict[str, str]] = []
    try:
        if root.is_dir():
            for child in sorted(root.iterdir()):
                if not (child / "session.json").is_file():
                    continue
                if child.name.endswith(".sqlite3"):
                    continue
                try:
                    journal = SessionJournal.open(child)
                    _, n = _upsert_journal(conn, journal)
                    event_rows += n
                    indexed += 1
                except Exception as exc:  # noqa: BLE001 — continue scan; surface errors
                    errors.append({"path": str(child), "error": str(exc)})
        conn.commit()
    finally:
        conn.close()
    return {
        "ok": True,
        "ready": False,
        "mode": "rebuild",
        "index": str(path),
        "sessions": indexed,
        "events": event_rows,
        "errors": errors,
        "honesty": (
            "SQLite index is a rebuildable query cache over JSONL. "
            "Seal/verify still bind events.jsonl — index ≠ PASS."
        ),
    }


def query_index(
    db_path: Path,
    *,
    kind: str = "",
    tool: str = "",
    call_id: str = "",
    session_id: str = "",
    limit: int = 100,
) -> dict[str, Any]:
    """Query indexed events. Empty filters match all (bounded by limit)."""
    path = db_path.resolve()
    if not path.is_file():
        return {
            "ok": False,
            "ready": False,
            "error": f"index missing: {path} — run: blackbox index",
            "rows": [],
        }
    clauses: list[str] = []
    params: list[Any] = []
    if kind:
        clauses.append("kind = ?")
        params.append(kind)
    if tool:
        clauses.append("tool_name = ?")
        params.append(tool)
    if call_id:
        clauses.append("call_id = ?")
        params.append(call_id)
    if session_id:
        clauses.append("session_id = ?")
        params.append(session_id)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    lim = max(1, min(int(limit), 5000))
    sql = (
        "SELECT session_id, seq, ts, kind, call_id, tool_name, event_hash "
        f"FROM events{where} ORDER BY session_id, seq LIMIT ?"
    )
    params.append(lim)
    conn = _connect(path)
    try:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()
    return {
        "ok": True,
        "ready": False,
        "index": str(path),
        "count": len(rows),
        "rows": rows,
        "honesty": "Query results are index projections — re-verify JSONL for integrity claims. Not PASS.",
    }


def list_indexed_sessions(db_path: Path) -> dict[str, Any]:
    path = db_path.resolve()
    if not path.is_file():
        return {"ok": False, "ready": False, "error": f"index missing: {path}", "sessions": []}
    conn = _connect(path)
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT session_id, path, status, label, agent, events, tip_hash, indexed_utc FROM sessions "
            "ORDER BY indexed_utc DESC"
        ).fetchall()]
    finally:
        conn.close()
    return {
        "ok": True,
        "ready": False,
        "sessions": rows,
        "honesty": "Indexed session list — not PASS.",
    }
