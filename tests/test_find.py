"""Lookup events by call_id."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.find import FindError, build_find, write_find
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.record import record_tool


class TestFind(unittest.TestCase):
    def test_find_cli_mcp_refuse(self) -> None:
        self.assertIn("blackbox_find", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="find")
            record_tool(j, phase="call", name="demo", call_id="c1", arguments={})
            record_tool(
                j, phase="result", name="demo", call_id="c1", result={"ok": True}
            )
            record_tool(j, phase="call", name="hang", call_id="c2", arguments={})

            paired = build_find(j, "c1")
            self.assertTrue(paired["ok"])
            self.assertFalse(paired["ready"])
            self.assertEqual(paired["pair_status"], "paired")
            self.assertEqual(paired["matched"], 2)
            self.assertTrue(paired["found"])

            unmatched = build_find(j, "c2")
            self.assertEqual(unmatched["pair_status"], "unmatched_call")
            self.assertEqual(unmatched["matched"], 1)

            missing = build_find(j, "nope")
            self.assertEqual(missing["pair_status"], "not_found")
            self.assertFalse(missing["found"])

            with self.assertRaises(FindError):
                build_find(j, "")

            html = write_find(j, j.root / "find.html", "c1", fmt="html")
            self.assertTrue(html.get("written"))
            self.assertIn("ready=false", (j.root / "find.html").read_text(encoding="utf-8"))
            rc = cli_main(
                ["--json", "find", "--session", str(j.root), "--call-id", "c1", "--html"]
            )
            self.assertEqual(rc, 0)
            mcp = _handle_stub(
                Recorder(j), "blackbox_find", {"call_id": "c2", "html": True}
            )
            self.assertTrue(mcp.get("ok"))
            self.assertEqual(mcp.get("pair_status"), "unmatched_call")
            refuse = _handle_stub(Recorder(j), "blackbox_find", {"call_id": ""})
            self.assertFalse(refuse.get("ok"))


if __name__ == "__main__":
    unittest.main()
