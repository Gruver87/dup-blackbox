"""Upstream JSON-RPC error must close the pending call pair (≠ PASS)."""

from __future__ import annotations

import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, serve_upstream


class _GateStdout:
    """Yields one reply only after the first stdin write (request forwarded)."""

    def __init__(self, reply: str, gate: threading.Event) -> None:
        self._reply = reply
        self._gate = gate

    def __iter__(self):
        self._gate.wait(timeout=3.0)
        yield self._reply


class _FakeStdin:
    def __init__(self, gate: threading.Event) -> None:
        self._buf = io.StringIO()
        self._gate = gate

    def write(self, data: str) -> int:
        n = self._buf.write(data)
        self._gate.set()
        return n

    def flush(self) -> None:
        return None

    def close(self) -> None:
        return None


class _FakeProc:
    def __init__(self, reply: str) -> None:
        self._gate = threading.Event()
        self.stdin = _FakeStdin(self._gate)
        self.stdout = _GateStdout(reply, self._gate)
        self.stderr = None
        self.returncode = 0

    def wait(self, timeout: float | None = None) -> int:
        return 0


class UpstreamErrorPairTests(unittest.TestCase):
    def test_jsonrpc_error_records_result(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="up-err")
            rec = Recorder(j)
            reply = (
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 7,
                        "error": {"code": -32000, "message": "upstream boom"},
                    }
                )
                + "\n"
            )
            fake = _FakeProc(reply)
            req = (
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 7,
                        "method": "tools/call",
                        "params": {"name": "demo.echo", "arguments": {}},
                    }
                )
                + "\n"
            )
            buf = io.StringIO()
            with mock.patch("subprocess.Popen", return_value=fake), mock.patch(
                "sys.stdin", io.StringIO(req)
            ), redirect_stdout(buf):
                serve_upstream(rec, ["fake-upstream"])
            for t in threading.enumerate():
                if t.daemon and t is not threading.main_thread():
                    t.join(timeout=2.0)
            kinds = [e.kind for e in j.iter_events()]
            self.assertIn("mcp.tools.call", kinds)
            self.assertIn("mcp.tools.result", kinds)
            results = [e for e in j.iter_events() if e.kind == "mcp.tools.result"]
            self.assertTrue(results)
            self.assertTrue(bool((results[0].payload or {}).get("is_error")))


if __name__ == "__main__":
    unittest.main()
