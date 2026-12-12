"""Enriched sessions listing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import append_note
from dup_blackbox.seal import seal_session
from dup_blackbox.sessions import list_sessions


class TestSessionsList(unittest.TestCase):
    def test_list_filter_deep(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = SessionJournal.create(root, label="a")
            append_note(a, "checkpoint")
            a.append("session.close", {"reason": "t"})
            seal_session(a)
            b = SessionJournal.create(root, label="b")
            data = list_sessions(root, deep=True)
            self.assertFalse(data["ready"])
            self.assertGreaterEqual(data["count"], 2)
            sealed = [s for s in data["sessions"] if s["sealed"]]
            self.assertEqual(len(sealed), 1)
            self.assertTrue(sealed[0]["chain_ok"])
            self.assertEqual(sealed[0]["notes"], 1)
            closed = list_sessions(root, status="sealed")
            self.assertEqual(closed["count"], 1)
            limited = list_sessions(root, limit=1)
            self.assertEqual(limited["count"], 1)

    def test_cli_mcp(self) -> None:
        self.assertIn("blackbox_sessions", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="mcp-list")
            self.assertEqual(cli_main(["--json", "sessions", "--dir", str(Path(tmp)), "--deep"]), 0)
            out = _handle_stub(Recorder(j), "blackbox_sessions", {"deep": True, "limit": 10})
            self.assertTrue(out.get("ok") or out.get("count", 0) >= 1)
            self.assertFalse(out.get("ready"))
            self.assertGreaterEqual(out.get("count"), 1)


if __name__ == "__main__":
    unittest.main()
