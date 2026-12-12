"""Duplicate call_id inventory."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.dupes import build_dupes, write_dupes
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.record import record_tool
from dup_blackbox.seal import seal_session


class TestDupes(unittest.TestCase):
    def test_dupes_cli_mcp_seal(self) -> None:
        self.assertIn("blackbox_dupes", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="dupes")
            # reuse call_id c1 twice as call
            record_tool(j, phase="call", name="demo", call_id="c1", arguments={})
            record_tool(j, phase="call", name="demo", call_id="c1", arguments={"x": 1})
            record_tool(
                j, phase="result", name="demo", call_id="c1", result={"ok": True}
            )
            # unique id — not a dupe
            record_tool(j, phase="call", name="solo", call_id="c2", arguments={})
            record_tool(
                j, phase="result", name="solo", call_id="c2", result={"ok": True}
            )

            data = build_dupes(j)
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertEqual(data["matched"], 1)
            row = data["dupes"][0]
            self.assertEqual(row["call_id"], "c1")
            self.assertEqual(row["call_count"], 2)
            self.assertEqual(row["result_count"], 1)
            self.assertTrue(row["duplicate_calls"])

            html = write_dupes(j, j.root / "dupes.html", fmt="html")
            self.assertTrue(html.get("written"))
            self.assertIn("ready=false", (j.root / "dupes.html").read_text(encoding="utf-8"))
            rc = cli_main(["--json", "dupes", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_dupes", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertEqual(mcp.get("matched"), 1)

            j.append("session.close", {"reason": "t"})
            seal = seal_session(j, skip_proofpack=True)
            exports = seal.get("exports") or {}
            self.assertTrue((j.root / "dupes.json").is_file())
            self.assertEqual(exports.get("dupes_count"), 1)


if __name__ == "__main__":
    unittest.main()
