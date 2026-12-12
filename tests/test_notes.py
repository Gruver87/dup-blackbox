"""operator.note annotations."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import NoteError, append_note, list_notes, write_notes


class TestNotes(unittest.TestCase):
    def test_append_and_refuse(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="note")
            out = append_note(j, "observed restart between tools", tag="ops")
            self.assertTrue(out["ok"])
            self.assertFalse(out["ready"])
            self.assertEqual(out["kind"], "operator.note")
            kinds = [e.kind for e in j.iter_events()]
            self.assertIn("operator.note", kinds)
            with self.assertRaises(NoteError):
                append_note(j, "")
            with self.assertRaises(NoteError):
                append_note(j, "this is PASS theatre")
            with self.assertRaises(NoteError):
                append_note(j, "ok note", tag="soak")

    def test_cli_mcp(self) -> None:
        self.assertIn("blackbox_note", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="cli-note")
            rc = cli_main(
                ["--json", "note", "--session", str(j.root), "--text", "lab checkpoint", "--tag", "lab"]
            )
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_note", {"text": "second note"})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            bad = _handle_stub(Recorder(j), "blackbox_note", {"text": "authentic seal"})
            self.assertFalse(bad.get("ok"))

    def test_list_export_cli_mcp(self) -> None:
        self.assertIn("blackbox_notes", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="notes-list")
            append_note(j, "one", tag="ops")
            append_note(j, "two", tag="lab")
            listed = list_notes(j, tag="ops")
            self.assertTrue(listed["ok"])
            self.assertFalse(listed["ready"])
            self.assertEqual(listed["matched"], 1)
            self.assertEqual(listed["returned"], 1)
            html = write_notes(j, j.root / "notes.html", fmt="html")
            self.assertTrue((j.root / "notes.html").is_file())
            self.assertIn("ready=false", (j.root / "notes.html").read_text(encoding="utf-8"))
            self.assertIn("notes.html", str(html.get("written") or ""))
            rc = cli_main(
                ["--json", "notes", "--session", str(j.root), "--html", "--tag", "lab"]
            )
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_notes", {"html": True, "limit": 1})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertEqual(mcp.get("returned"), 1)


if __name__ == "__main__":
    unittest.main()
