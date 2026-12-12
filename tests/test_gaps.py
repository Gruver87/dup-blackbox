"""capture.gap inventory list/export."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.gaps import list_gaps, write_gaps
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.seal import seal_session


class TestGaps(unittest.TestCase):
    def test_list_export_cli_mcp_seal(self) -> None:
        self.assertIn("blackbox_gaps", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="gaps-list")
            j.append(
                "capture.gap",
                {
                    "reason": "upstream restart",
                    "note": "",
                    "ready": False,
                    "honesty": "gap",
                },
            )
            j.append(
                "capture.gap",
                {
                    "reason": "network blip",
                    "note": "ops",
                    "ready": False,
                    "honesty": "gap",
                },
            )
            listed = list_gaps(j)
            self.assertTrue(listed["ok"])
            self.assertFalse(listed["ready"])
            self.assertEqual(listed["matched"], 2)
            self.assertEqual(listed["returned"], 2)
            html = write_gaps(j, j.root / "gaps.html", fmt="html", limit=1)
            self.assertTrue((j.root / "gaps.html").is_file())
            self.assertIn("ready=false", (j.root / "gaps.html").read_text(encoding="utf-8"))
            self.assertEqual(html.get("returned"), 1)
            rc = cli_main(["--json", "gaps", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_gaps", {"html": True, "limit": 1})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertEqual(mcp.get("returned"), 1)

            j.append("session.close", {"reason": "t"})
            seal = seal_session(j)
            exports = seal.get("exports") or {}
            self.assertEqual(exports.get("gaps_count"), 2)
            self.assertTrue((j.root / "gaps.json").is_file())
            self.assertIn("gaps.html", str(exports.get("gaps_html") or ""))


if __name__ == "__main__":
    unittest.main()
