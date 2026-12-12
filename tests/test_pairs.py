"""Tool call/result pairing inventory."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.pairs import build_pairs, write_pairs
from dup_blackbox.record import record_tool
from dup_blackbox.seal import seal_session


class TestPairs(unittest.TestCase):
    def test_pairs_cli_mcp_seal(self) -> None:
        self.assertIn("blackbox_pairs", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="pairs")
            record_tool(j, phase="call", name="demo", call_id="c1", arguments={"a": 1})
            record_tool(j, phase="result", name="demo", call_id="c1", result={"ok": True})
            record_tool(j, phase="call", name="hang", call_id="c2", arguments={})
            record_tool(
                j, phase="result", name="ghost", call_id="c99", result={"x": 1}, is_error=True
            )
            data = build_pairs(j)
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertEqual(data["paired"], 1)
            self.assertEqual(data["unmatched_calls"], 1)
            self.assertEqual(data["orphan_results"], 1)
            self.assertEqual(data["unmatched"][0]["call_id"], "c2")
            self.assertEqual(data["orphans"][0]["call_id"], "c99")
            html = write_pairs(j, j.root / "pairs.html", fmt="html")
            self.assertIn("ready=false", (j.root / "pairs.html").read_text(encoding="utf-8"))
            self.assertTrue(html.get("written"))
            rc = cli_main(["--json", "pairs", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_pairs", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertEqual(mcp.get("unmatched_calls"), 1)

            j.append("session.close", {"reason": "t"})
            seal = seal_session(j, skip_proofpack=True)
            exports = seal.get("exports") or {}
            self.assertTrue((j.root / "pairs.json").is_file())
            self.assertEqual(exports.get("pairs_unmatched"), 1)
            self.assertEqual(exports.get("pairs_orphans"), 1)


if __name__ == "__main__":
    unittest.main()
