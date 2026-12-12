"""Session event time span inventory."""

from __future__ import annotations

import time
import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import append_note
from dup_blackbox.seal import seal_session
from dup_blackbox.span import build_span, write_span


class TestSpan(unittest.TestCase):
    def test_span_cli_mcp_seal(self) -> None:
        self.assertIn("blackbox_span", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="span")
            before = build_span(j)
            self.assertTrue(before["ok"])
            self.assertFalse(before["ready"])
            base_events = int(before["events"] or 0)
            self.assertGreaterEqual(base_events, 1)  # session.start at create

            append_note(j, "a")
            time.sleep(0.05)
            append_note(j, "b")
            data = build_span(j)
            self.assertFalse(data["empty"])
            self.assertEqual(data["events"], base_events + 2)
            self.assertIsNotNone(data["duration_sec"])
            self.assertGreaterEqual(float(data["duration_sec"]), 0.0)
            self.assertEqual(data["last"]["seq"], base_events + 2)
            html = write_span(j, j.root / "span.html", fmt="html")
            self.assertTrue(html.get("written"))
            self.assertIn("ready=false", (j.root / "span.html").read_text(encoding="utf-8"))
            rc = cli_main(["--json", "span", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_span", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertEqual(mcp.get("events"), base_events + 2)

            j.append("session.close", {"reason": "t"})
            seal = seal_session(j, skip_proofpack=True)
            exports = seal.get("exports") or {}
            self.assertTrue((j.root / "span.json").is_file())
            self.assertEqual(exports.get("span_events"), base_events + 3)
            self.assertIsNotNone(exports.get("span_duration_sec"))


if __name__ == "__main__":
    unittest.main()
