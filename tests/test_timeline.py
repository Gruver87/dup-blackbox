"""Filtered timeline listing + HTML/JSON export."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import append_note
from dup_blackbox.timeline import build_timeline, write_timeline


class TestTimeline(unittest.TestCase):
    def test_kind_limit_since(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="tl")
            append_note(j, "one")
            append_note(j, "two")
            j.append("session.close", {"reason": "t"})
            all_rows = build_timeline(j, hash_chars=0)
            self.assertFalse(all_rows["ready"])
            self.assertEqual(all_rows.get("schema"), "dup.blackbox.timeline/1")
            self.assertGreaterEqual(all_rows["total_events"], 3)
            notes = build_timeline(j, kind="operator.note")
            self.assertEqual(notes["matched"], 2)
            self.assertEqual(notes["returned"], 2)
            limited = build_timeline(j, kind="operator.*", limit=1)
            self.assertEqual(limited["matched"], 2)
            self.assertEqual(limited["returned"], 1)
            since = build_timeline(j, since_seq=2)
            self.assertTrue(all(r["seq"] > 2 for r in since["events"]))

    def test_write_html_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="tl-html")
            append_note(j, "export me")
            html_path = Path(tmp) / "t.html"
            written = write_timeline(j, html_path, fmt="html", kind="operator.note")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("not PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(
                cli_main(["--json", "timeline", "--session", str(j.root), "--html"]),
                0,
            )
            self.assertTrue((j.root / "timeline.html").is_file())

    def test_cli_mcp(self) -> None:
        self.assertIn("blackbox_timeline", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="tl-mcp")
            append_note(j, "x")
            self.assertEqual(
                cli_main(["--json", "timeline", "--session", str(j.root), "--kind", "operator.note"]),
                0,
            )
            out = _handle_stub(Recorder(j), "blackbox_timeline", {"kind": "operator.*", "limit": 5})
            self.assertTrue(out.get("ok"))
            self.assertFalse(out.get("ready"))
            self.assertGreaterEqual(out.get("returned"), 1)
            mcp_html = _handle_stub(Recorder(j), "blackbox_timeline", {"html": True})
            self.assertTrue(mcp_html.get("ok"))
            self.assertTrue(Path(mcp_html["written"]).is_file())


if __name__ == "__main__":
    unittest.main()

