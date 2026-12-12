"""operator.note annotations."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import NoteError, append_note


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


if __name__ == "__main__":
    unittest.main()
