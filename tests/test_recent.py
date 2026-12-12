"""recent events window + doctor tools count."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.doctor import run_doctor
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import append_note
from dup_blackbox.recent import build_recent, write_recent
from dup_blackbox.seal import seal_session


class TestRecent(unittest.TestCase):
    def test_recent_cli_mcp_seal(self) -> None:
        self.assertIn("blackbox_recent", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="recent")
            for i in range(5):
                append_note(j, f"n{i}")
            data = build_recent(j, limit=2, kind="operator.note")
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertEqual(data["returned"], 2)
            self.assertEqual(data["matched"], 5)
            self.assertEqual(data["events"][0]["seq"] < data["events"][1]["seq"], True)
            filt = build_recent(j, limit=10, kind="operator.note")
            self.assertEqual(filt["returned"], 5)
            html = write_recent(j, j.root / "recent.html", fmt="html", limit=3)
            self.assertEqual(html.get("returned"), 3)
            self.assertIn("ready=false", (j.root / "recent.html").read_text(encoding="utf-8"))
            rc = cli_main(
                ["--json", "recent", "--session", str(j.root), "--limit", "2", "--html"]
            )
            self.assertEqual(rc, 0)
            mcp = _handle_stub(
                Recorder(j), "blackbox_recent", {"html": True, "limit": 2, "kind": "operator.note"}
            )
            self.assertTrue(mcp.get("ok"))
            self.assertEqual(mcp.get("returned"), 2)

            j.append("session.close", {"reason": "t"})
            seal = seal_session(j, skip_proofpack=True)
            exports = seal.get("exports") or {}
            self.assertTrue((j.root / "recent.json").is_file())
            self.assertGreaterEqual(int(exports.get("recent_returned") or 0), 1)

    def test_doctor_tools_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shallow = run_doctor(sessions_root=Path(tmp), deep=False)
            self.assertTrue(shallow.get("ok"))
            self.assertFalse(shallow.get("ready"))
            self.assertGreaterEqual(int(shallow.get("tools") or 0), 10)


if __name__ == "__main__":
    unittest.main()
