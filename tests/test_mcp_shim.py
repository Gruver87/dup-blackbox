"""MCP stub shim records tools/call + result."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from dup_blackbox import __version__
from dup_blackbox.errors import JournalError
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools, serve_stub
from dup_blackbox.seal import verify_session


class TestMcpShim(unittest.TestCase):
    def test_stub_doctor_and_holes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="shim")
            rec = Recorder(j)
            doc = _handle_stub(rec, "blackbox_doctor")
            self.assertTrue(doc.get("ok"))
            self.assertFalse(doc.get("ready"))
            holes = _handle_stub(rec, "blackbox_holes")
            self.assertIn("still_attackable", holes)
            self.assertFalse(holes.get("ready"))
            self.assertIn("blackbox_init", [t["name"] for t in _stub_tools()])
            created = _handle_stub(rec, "blackbox_init", {"label": "sibling"})
            self.assertTrue(created.get("ok"))
            self.assertFalse(created.get("ready"))
            self.assertTrue(Path(created["session"]).is_dir())
            self.assertEqual(created.get("active_session"), str(j.root))
            self.assertNotEqual(created.get("session"), str(j.root))
            self.assertIn("unchanged", str(created.get("honesty") or "").lower())

    def test_stub_claim_readiness_seal_verify(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="shim2")
            rec = Recorder(j)
            bad = _handle_stub(rec, "blackbox_claim", {"text": "this is PASS"})
            self.assertFalse(bad.get("ok"))
            good = _handle_stub(rec, "blackbox_claim", {"text": "recorded shim path"})
            self.assertTrue(good.get("ok"))
            self.assertFalse(good.get("ready"))
            sealed = _handle_stub(rec, "blackbox_seal")
            self.assertTrue(sealed.get("ok"))
            verified = _handle_stub(rec, "blackbox_verify")
            self.assertTrue(verified.get("ok"))
            ready = _handle_stub(rec, "blackbox_readiness")
            self.assertFalse(ready.get("ready"))
            self.assertTrue(ready.get("sealed"))
            with self.assertRaises(JournalError):
                j.append("note", {"text": "post-seal"})

    def test_mcp_seal_via_rpc_verify_ok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="shim-seal")
            rec = Recorder(j)
            reqs = [
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {"name": "blackbox_seal", "arguments": {}},
                    }
                )
                + "\n"
            ]
            buf = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO("".join(reqs))), redirect_stdout(buf):
                serve_stub(rec, profile="core")
            v = verify_session(j)
            self.assertTrue(v["ok"])
            self.assertFalse(v["ready"])

    def test_serve_stub_tools_call_records_pair(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="shim-rpc")
            rec = Recorder(j)
            reqs = [
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {"name": "blackbox_doctor", "arguments": {}},
                    }
                )
                + "\n"
            ]
            buf = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO("".join(reqs))), redirect_stdout(buf):
                serve_stub(rec, profile="full")
            kinds = [e.kind for e in j.iter_events()]
            self.assertIn("mcp.tools.call", kinds)
            self.assertIn("mcp.tools.result", kinds)
            out = buf.getvalue()
            self.assertIn('"isError": false', out)
            self.assertIn(__version__, out)

    def test_post_seal_claim_returns_json_not_crash(self) -> None:
        """After seal, mutating tools must JSON-refuse — stdio must stay alive."""
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="shim-post-seal")
            rec = Recorder(j)
            seal_req = (
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {
                            "name": "blackbox_seal",
                            "arguments": {"skip_proofpack": True},
                        },
                    }
                )
                + "\n"
            )
            claim_req = (
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {
                            "name": "blackbox_claim",
                            "arguments": {"text": "post seal should refuse"},
                        },
                    }
                )
                + "\n"
            )
            buf = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO(seal_req + claim_req)), redirect_stdout(
                buf
            ):
                code = serve_stub(rec, profile="full")
            self.assertEqual(code, 0)
            out = buf.getvalue()
            self.assertIn('"id": 2', out)
            self.assertIn("isError", out)
            self.assertIn("sealed", out.lower())
            lines = [ln for ln in out.splitlines() if ln.strip().startswith("{")]
            self.assertGreaterEqual(len(lines), 2)


if __name__ == "__main__":
    unittest.main()
