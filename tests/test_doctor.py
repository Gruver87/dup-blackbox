"""Doctor inventory + deep scan."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.doctor import run_doctor, write_doctor
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub
from dup_blackbox.seal import seal_session


class TestDoctor(unittest.TestCase):
    def test_doctor_deep_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="doc")
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            shallow = run_doctor(sessions_root=root, deep=False)
            self.assertTrue(shallow["ok"])
            self.assertFalse(shallow["ready"])
            self.assertEqual(shallow.get("schema"), "dup.blackbox.doctor/1")
            self.assertNotIn("deep", shallow)

            deep = run_doctor(sessions_root=root, deep=True)
            self.assertTrue(deep["ok"])
            self.assertFalse(deep["ready"])
            self.assertEqual(deep["deep"]["sessions"], 1)
            self.assertEqual(deep["deep"]["sealed"], 1)
            self.assertEqual(deep["deep"]["broken_chains"], [])

            html_path = root / "doctor.html"
            written = write_doctor(root, html_path, fmt="html", deep=True)
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("not PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(
                cli_main(["--json", "doctor", "--dir", str(root), "--deep", "--html"]),
                0,
            )

    def test_mcp_doctor_deep_and_pack_refuse_unsealed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="mcp-doc")
            rec = Recorder(j)
            doc = _handle_stub(rec, "blackbox_doctor", {"deep": True})
            self.assertIn("deep", doc)
            self.assertFalse(doc.get("ready"))
            bad = _handle_stub(rec, "blackbox_pack", {})
            self.assertFalse(bad.get("ok"))
            mcp_html = _handle_stub(rec, "blackbox_doctor", {"deep": True, "html": True})
            self.assertFalse(mcp_html.get("ready"))
            self.assertTrue(Path(mcp_html["written"]).is_file())


if __name__ == "__main__":
    unittest.main()
