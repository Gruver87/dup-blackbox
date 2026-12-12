"""Session manifest inventory."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.manifest import MANIFEST_SCHEMA, build_manifest, write_manifest
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.seal import seal_session


class TestManifest(unittest.TestCase):
    def test_build_and_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="man")
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            data = build_manifest(j)
            self.assertEqual(data["schema"], MANIFEST_SCHEMA)
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertTrue(data["sealed"])
            names = {f["name"] for f in data["files"] if f.get("present")}
            self.assertIn("events.jsonl", names)
            self.assertIn("seal.json", names)
            out = root / "out" / "manifest.json"
            written = write_manifest(j, out)
            self.assertTrue(out.is_file())
            self.assertEqual(written.get("written"), str(out.resolve()))
            loaded = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(loaded["schema"], MANIFEST_SCHEMA)
            html_path = root / "manifest.html"
            html_written = write_manifest(j, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("not PASS", text)
            self.assertEqual(html_written.get("format"), "html")

    def test_cli_and_mcp(self) -> None:
        self.assertIn("blackbox_manifest", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="mcp-man")
            j.append("note", {"text": "x"})
            rc = cli_main(["--json", "manifest", "--session", str(j.root)])
            self.assertEqual(rc, 0)
            out = _handle_stub(Recorder(j), "blackbox_manifest", {})
            self.assertTrue(out.get("ok"))
            self.assertFalse(out.get("ready"))
            self.assertEqual(out.get("schema"), MANIFEST_SCHEMA)
            self.assertEqual(cli_main(["--json", "manifest", "--session", str(j.root), "--html"]), 0)
            mcp_html = _handle_stub(Recorder(j), "blackbox_manifest", {"html": True})
            self.assertFalse(mcp_html.get("ready"))
            self.assertTrue(Path(mcp_html["written"]).is_file())


if __name__ == "__main__":
    unittest.main()
