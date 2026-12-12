"""SQLite secondary index over BlackBox sessions.

JSONL hash-chain remains the source of truth. The index is rebuildable,
never authoritative for seal/verify, and never implies ready/PASS.
"""

from __future__ import annotations

import json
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
        "schema": "dup.blackbox.query/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "index": str(path),
        "filter": {
            "kind": kind or None,
            "tool": tool or None,
            "call_id": call_id or None,
            "session_id": session_id or None,
            "limit": lim,
        },
        "count": len(rows),
        "rows": rows,
        "honesty": "Query results are index projections — re-verify JSONL for integrity claims. Not PASS.",
    }


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_query_html(data: dict[str, Any]) -> str:
    """Minimal HTML index query report — honesty banner first; never paints PASS."""
    filt = data.get("filter") or {}
    rows = data.get("rows") or []
    body = "".join(
        "<tr>"
        f"<td>{_esc(r.get('session_id'))}</td>"
        f"<td>{_esc(r.get('seq'))}</td>"
        f"<td>{_esc(r.get('kind'))}</td>"
        f"<td>{_esc(r.get('tool_name') or '-')}</td>"
        f"<td>{_esc(r.get('call_id') or '-')}</td>"
        f"<td><code>{_esc(str(r.get('event_hash') or '')[:16])}…</code></td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox query — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox query</h1>
<div class="banner">{_esc(data.get("honesty") or data.get("error"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">ok={_esc(data.get("ok"))}</span>
<span class="pill">count={_esc(data.get("count", 0))}</span></p>
<p class="muted">index <code>{_esc(data.get("index"))}</code><br/>
kind={_esc(filt.get("kind"))} tool={_esc(filt.get("tool"))}
call_id={_esc(filt.get("call_id"))} session_id={_esc(filt.get("session_id"))}
limit={_esc(filt.get("limit"))}</p>
<table>
<thead><tr><th>session</th><th>#</th><th>kind</th><th>tool</th><th>call</th><th>hash</th></tr></thead>
<tbody>
{body or "<tr><td colspan='6' class='muted'>(no rows)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_query(
    db_path: Path,
    dest: Path,
    *,
    fmt: str = "json",
    kind: str = "",
    tool: str = "",
    call_id: str = "",
    session_id: str = "",
    limit: int = 100,
) -> dict[str, Any]:
    """Run index query and write JSON or HTML. Index ≠ seal / ≠ PASS."""
    data = query_index(
        db_path,
        kind=kind,
        tool=tool,
        call_id=call_id,
        session_id=session_id,
        limit=limit,
    )
    if "generated_utc" not in data:
        data["generated_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if "schema" not in data:
        data["schema"] = "dup.blackbox.query/1"
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_query_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data


def render_index_html(data: dict[str, Any]) -> str:
    """Minimal HTML index rebuild/upsert report — honesty banner first; never paints PASS."""
    rows = data.get("indexed_sessions") or []
    body = "".join(
        "<tr>"
        f"<td>{_esc(r.get('session_id'))}</td>"
        f"<td>{_esc(r.get('status'))}</td>"
        f"<td>{_esc(r.get('events'))}</td>"
        f"<td>{_esc(r.get('label') or '-')}</td>"
        f"<td><code>{_esc(str(r.get('tip_hash') or '')[:16])}…</code></td>"
        f"<td>{_esc(r.get('indexed_utc') or '-')}</td>"
        "</tr>"
        for r in rows
    )
    err_rows = data.get("errors") or []
    err_body = "".join(
        "<tr>"
        f"<td colspan='2'><code>{_esc(e.get('path'))}</code></td>"
        f"<td colspan='4'>{_esc(e.get('error'))}</td>"
        "</tr>"
        for e in err_rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox index — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox index</h1>
<div class="banner">{_esc(data.get("honesty") or data.get("error"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">ok={_esc(data.get("ok"))}</span>
<span class="pill">mode={_esc(data.get("mode"))}</span>
<span class="pill">sessions={_esc(data.get("sessions", data.get("session_id", "-")))}</span>
<span class="pill">events={_esc(data.get("events", 0))}</span></p>
<p class="muted">index <code>{_esc(data.get("index"))}</code></p>
<table>
<thead><tr><th>session</th><th>status</th><th>events</th><th>label</th><th>tip</th><th>indexed</th></tr></thead>
<tbody>
{body or "<tr><td colspan='6' class='muted'>(no indexed sessions listed)</td></tr>"}
{err_body}
</tbody>
</table>
</body></html>
"""


def write_index_report(data: dict[str, Any], dest: Path, *, fmt: str = "json") -> dict[str, Any]:
    """Write index rebuild/upsert report as JSON or HTML. Index ≠ seal / ≠ PASS."""
    out = dict(data)
    out.setdefault("schema", "dup.blackbox.index/1")
    out.setdefault(
        "generated_utc",
        time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    )
    out.setdefault("ready", False)
    index_path = out.get("index")
    if index_path and "indexed_sessions" not in out:
        listed = list_indexed_sessions(Path(str(index_path)))
        if listed.get("ok"):
            out["indexed_sessions"] = listed.get("sessions") or []
        else:
            out["indexed_sessions"] = []
            if listed.get("error"):
                out.setdefault("list_error", listed.get("error"))
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_index_html(out), encoding="utf-8")
    else:
        dest.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out["written"] = str(dest)
    out["format"] = fmt
    return out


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
