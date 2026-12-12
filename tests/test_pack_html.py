"""Recipient browser HTML — hash only, never PASS."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.pack import pack_session
from dup_blackbox.pack_html import SCHEMA, write_recipient_html
from dup_blackbox.seal import seal_session


class TestPackHtml(unittest.TestCase):
    def test_pack_html_cli_and_module(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            j = SessionJournal.create(base / "s", label="html")
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            zpath = base / "s.bbpack.zip"
            pack_session(j, zpath)
            out = base / "custom.verify_offline.html"
            data = write_recipient_html(zpath, out)
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertEqual(data.get("schema"), SCHEMA)
            text = out.read_text(encoding="utf-8")
            self.assertIn("Browser SHA-256 check only", text)
            self.assertIn("never PASS", text)
            self.assertIn("ready", text)
            self.assertNotRegex(text, r'(?i)"pass"\s*:')
            self.assertEqual(cli_main(["--json", "pack-html", "--pack", str(zpath)]), 0)
