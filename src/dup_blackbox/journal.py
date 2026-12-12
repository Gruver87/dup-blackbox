"""Hash-chained append-only event journal (JSONL)."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from dup_blackbox.errors import JournalError, SessionError

GENESIS = "0" * 64
EVENTS_NAME = "events.jsonl"
META_NAME = "session.json"


def _canonical(obj: dict[str, Any]) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_payload(payload: Any) -> str:
    """Stable digest of an arbitrary JSON-serializable payload (never stores secrets as values)."""
    try:
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    except TypeError:
        raw = repr(payload).encode("utf-8")
    return sha256_hex(raw)


@dataclass(frozen=True)
class Event:
    seq: int
    ts: float
    kind: str
    payload: dict[str, Any]
    prev_hash: str
    event_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "ts": self.ts,
            "kind": self.kind,
            "payload": self.payload,
            "prev_hash": self.prev_hash,
            "event_hash": self.event_hash,
        }


class SessionJournal:
    """One local session directory with hash-chained events.jsonl."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.events_path = self.root / EVENTS_NAME
        self.meta_path = self.root / META_NAME

    @classmethod
    def create(cls, base_dir: Path, *, label: str = "", agent: str = "") -> "SessionJournal":
        base = base_dir.resolve()
        base.mkdir(parents=True, exist_ok=True)
        sid = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
        root = base / sid
        if root.exists():
            raise SessionError(f"session path already exists: {root}")
        root.mkdir(parents=True, exist_ok=False)
        journal = cls(root)
        meta = {
            "schema": "dup.blackbox.session/1",
            "session_id": sid,
            "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "label": label or "",
            "agent": agent or "",
            "honesty": "Observed bytes only — not PASS, not soak, not authentic.",
            "status": "recording",
        }
        journal.meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        journal.events_path.write_text("", encoding="utf-8")
        journal.append("session.open", {"session_id": sid, "label": label, "agent": agent})
        return journal

    @classmethod
    def open(cls, root: Path) -> "SessionJournal":
        journal = cls(root)
        if not journal.meta_path.is_file() or not journal.events_path.is_file():
            raise SessionError(f"not a blackbox session: {root}")
        return journal

    def read_meta(self) -> dict[str, Any]:
        try:
            return json.loads(self.meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SessionError(f"unreadable session.json: {exc}") from exc

    def write_meta(self, meta: dict[str, Any]) -> None:
        self.meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _last_hash_and_seq(self) -> tuple[str, int]:
        prev = GENESIS
        seq = 0
        if not self.events_path.is_file() or self.events_path.stat().st_size == 0:
            return prev, seq
        with self.events_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise JournalError(f"corrupt events.jsonl: {exc}") from exc
                prev = str(row.get("event_hash") or "")
                seq = int(row.get("seq") or 0)
                if len(prev) != 64:
                    raise JournalError("corrupt event_hash length")
        return prev, seq

    def append(self, kind: str, payload: dict[str, Any] | None = None) -> Event:
        if not kind or not isinstance(kind, str):
            raise JournalError("event kind required")
        meta = self.read_meta()
        if meta.get("status") == "sealed":
            raise JournalError(
                "refuse: session is sealed — append would invalidate seal digests "
                "(not PASS; re-open a new session to record more)"
            )
        prev, seq = self._last_hash_and_seq()
        body = {
            "seq": seq + 1,
            "ts": time.time(),
            "kind": kind,
            "payload": payload or {},
            "prev_hash": prev,
        }
        event_hash = sha256_hex(_canonical(body))
        event = Event(
            seq=body["seq"],
            ts=body["ts"],
            kind=kind,
            payload=body["payload"],
            prev_hash=prev,
            event_hash=event_hash,
        )
        with self.events_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")
        return event

    def iter_events(self) -> Iterator[Event]:
        if not self.events_path.is_file():
            return
        with self.events_path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                    yield Event(
                        seq=int(row["seq"]),
                        ts=float(row["ts"]),
                        kind=str(row["kind"]),
                        payload=dict(row.get("payload") or {}),
                        prev_hash=str(row["prev_hash"]),
                        event_hash=str(row["event_hash"]),
                    )
                except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise JournalError(f"events.jsonl line {line_no}: {exc}") from exc

    def verify_chain(self) -> dict[str, Any]:
        """Verify hash chain. Fail-closed on any break."""
        prev = GENESIS
        count = 0
        for ev in self.iter_events():
            body = {
                "seq": ev.seq,
                "ts": ev.ts,
                "kind": ev.kind,
                "payload": ev.payload,
                "prev_hash": ev.prev_hash,
            }
            expect = sha256_hex(_canonical(body))
            if ev.prev_hash != prev:
                raise JournalError(f"chain break at seq={ev.seq}: prev_hash mismatch")
            if ev.event_hash != expect:
                raise JournalError(f"chain break at seq={ev.seq}: event_hash mismatch")
            if ev.seq != count + 1:
                raise JournalError(f"chain break at seq={ev.seq}: sequence gap")
            prev = ev.event_hash
            count += 1
        tip = prev if count else GENESIS
        return {
            "ok": True,
            "events": count,
            "tip_hash": tip,
            "honesty": "Chain integrity only — not PASS, not soak, not authentic.",
        }
