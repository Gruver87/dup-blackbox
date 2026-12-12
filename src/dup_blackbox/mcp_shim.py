"""Minimal MCP stdio shim that records tools/call into a BlackBox session.

Does not merge sibling MCP servers. Proxies JSON-RPC lines to an upstream command
when --upstream is set; otherwise acts as a recorder-only stub server with doctor tool.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any

from dup_blackbox import __version__
from dup_blackbox.journal import SessionJournal, digest_payload

SERVER_INFO = {"name": "dup-blackbox-mcp", "version": __version__}


def _write(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


class Recorder:
    def __init__(self, journal: SessionJournal) -> None:
        self.journal = journal
        self._lock = threading.Lock()

    def event(self, kind: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self.journal.append(kind, payload)


def _stub_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": "blackbox_doctor",
            "description": "BlackBox inventory. Not PASS. Returns version + session path.",
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        },
        {
            "name": "blackbox_holes",
            "description": "Hole map for the active recording session. Hole map ≠ PASS.",
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    ]


def _handle_stub(recorder: Recorder, name: str) -> dict[str, Any]:
    if name == "blackbox_doctor":
        return {
            "ok": True,
            "version": __version__,
            "session": str(recorder.journal.root),
            "ready": False,
            "honesty": "Doctor only — not PASS / not soak.",
        }
    if name == "blackbox_holes":
        from dup_blackbox.holes import build_hole_map

        return build_hole_map(recorder.journal)
    return {"ok": False, "error": f"unknown tool {name}", "ready": False}


def serve_stub(recorder: Recorder) -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            _write({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}})
            continue
        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}
        if method == "initialize":
            _write(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": params.get("protocolVersion") or "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": SERVER_INFO,
                    },
                }
            )
            continue
        if method == "notifications/initialized" or str(method).startswith("notifications/"):
            continue
        if method == "tools/list":
            _write({"jsonrpc": "2.0", "id": req_id, "result": {"tools": _stub_tools()}})
            continue
        if method == "tools/call":
            name = str(params.get("name") or "")
            call_id = uuid.uuid4().hex[:12]
            recorder.event(
                "mcp.tools.call",
                {
                    "call_id": call_id,
                    "name": name,
                    "arguments_digest": digest_payload(params.get("arguments") or {}),
                },
            )
            data = _handle_stub(recorder, name)
            is_err = bool(data.get("ok") is False and "error" in data)
            recorder.event(
                "mcp.tools.result",
                {
                    "call_id": call_id,
                    "name": name,
                    "is_error": is_err,
                    "result_digest": digest_payload(data),
                },
            )
            _write(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}],
                        "isError": is_err,
                    },
                }
            )
            continue
        if method == "ping":
            _write({"jsonrpc": "2.0", "id": req_id, "result": {}})
            continue
        _write(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        )
    return 0


def serve_upstream(recorder: Recorder, upstream: list[str]) -> int:
    """Line-proxy to upstream MCP; record tools/call + tools result envelopes."""
    proc = subprocess.Popen(
        upstream,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=sys.stderr,
        text=True,
        bufsize=1,
    )
    assert proc.stdin and proc.stdout
    pending: dict[Any, dict[str, Any]] = {}

    def reader() -> None:
        for line in proc.stdout:
            line = line.rstrip("\n")
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                sys.stdout.write(line + "\n")
                sys.stdout.flush()
                continue
            if "id" in msg and msg["id"] in pending and "result" in msg:
                meta = pending.pop(msg["id"])
                recorder.event(
                    "mcp.tools.result",
                    {
                        "call_id": meta["call_id"],
                        "name": meta["name"],
                        "is_error": bool((msg.get("result") or {}).get("isError")),
                        "result_digest": digest_payload(msg.get("result")),
                    },
                )
            sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            proc.stdin.write(line + "\n")
            proc.stdin.flush()
            continue
        if req.get("method") == "tools/call":
            params = req.get("params") or {}
            call_id = uuid.uuid4().hex[:12]
            name = str(params.get("name") or "")
            recorder.event(
                "mcp.tools.call",
                {
                    "call_id": call_id,
                    "name": name,
                    "arguments_digest": digest_payload(params.get("arguments") or {}),
                },
            )
            if "id" in req:
                pending[req["id"]] = {"call_id": call_id, "name": name}
        proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
        proc.stdin.flush()
    try:
        proc.stdin.close()
    except OSError:
        pass
    proc.wait(timeout=30)
    return int(proc.returncode or 0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="DUP BlackBox MCP shim (recorder)")
    ap.add_argument("--session", default="", help="Existing session directory")
    ap.add_argument("--sessions-dir", default="", help="Create session under this root")
    ap.add_argument("--label", default="mcp-shim")
    ap.add_argument("--upstream", nargs=argparse.REMAINDER, help="Upstream MCP command after --")
    args = ap.parse_args(argv)

    if args.session:
        journal = SessionJournal.open(Path(args.session))
    else:
        root = Path(args.sessions_dir) if args.sessions_dir else Path.home() / ".dup-blackbox" / "sessions"
        journal = SessionJournal.create(root, label=args.label, agent="mcp-shim")
        sys.stderr.write(f"[dup-blackbox-mcp] session={journal.root}\n")

    recorder = Recorder(journal)
    upstream = list(args.upstream or [])
    if upstream and upstream[0] == "--":
        upstream = upstream[1:]
    try:
        if upstream:
            return serve_upstream(recorder, upstream)
        return serve_stub(recorder)
    finally:
        meta = journal.read_meta()
        if meta.get("status") == "recording":
            journal.append("session.close", {"reason": "mcp-shim-exit"})
            meta["status"] = "closed"
            journal.write_meta(meta)


if __name__ == "__main__":
    raise SystemExit(main())
