"""summary + exports scan + seal --skip-proofpack batch."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.claims import assert_claim
from dup_blackbox.cli import main as cli_main
from dup_blackbox.exports_index import write_session_exports_index
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import append_note
from dup_blackbox.seal import seal_session, verify_session
from dup_blackbox.summary import build_summary, write_summary


class TestSummaryExports(unittest.TestCase):
    def test_summary_exports_cli_mcp(self) -> None:
        names = {t["name"] for t in _stub_tools()}
        self.assertIn("blackbox_summary", names)
        self.assertIn("blackbox_exports", names)
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="sum-exp")
            append_note(j, "n1", tag="ops")
            assert_claim(j, "c1")
            j.append(
                "capture.gap",
                {"reason": "blip", "note": "", "ready": False, "honesty": "gap"},
            )
            s = build_summary(j)
            self.assertTrue(s["ok"])
            self.assertFalse(s["ready"])
            self.assertEqual(s["counts"]["notes"], 1)
            self.assertEqual(s["counts"]["claims"], 1)
            self.assertEqual(s["counts"]["gaps"], 1)
            self.assertFalse(s["sealed"])
            written = write_summary(j, j.root / "summary.html", fmt="html")
            self.assertIn("ready=false", (j.root / "summary.html").read_text(encoding="utf-8"))
            self.assertTrue(written.get("written"))

            rc = cli_main(["--json", "summary", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_summary", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))

            # Seed an inspection file then scan exports (no reseal).
            write_summary(j, j.root / "summary.json", fmt="json")
            exp = write_session_exports_index(j, j.root / "exports_index.html", fmt="html")
            self.assertTrue(exp.get("ok"))
            self.assertTrue(exp.get("scanned"))
            self.assertGreaterEqual(int(exp.get("file_count") or 0), 1)
            self.assertTrue((j.root / "exports_index.json").is_file())
            rc2 = cli_main(["--json", "exports", "--session", str(j.root), "--html"])
            self.assertEqual(rc2, 0)
            mcp2 = _handle_stub(Recorder(j), "blackbox_exports", {"html": True})
            self.assertTrue(mcp2.get("ok"))
            self.assertFalse(mcp2.get("ready"))

    def test_seal_skip_proofpack_and_summary_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="skip-pp")
            j.append("session.close", {"reason": "t"})
            seal = seal_session(j, skip_proofpack=True)
            pp = seal.get("proofpack") or {}
            self.assertTrue(pp.get("skipped"))
            self.assertFalse(pp.get("ok"))
            self.assertFalse(pp.get("ready"))
            exports = seal.get("exports") or {}
            self.assertTrue((j.root / "summary.json").is_file())
            self.assertTrue((j.root / "summary.html").is_file())
            self.assertIn("summary.json", str(exports.get("summary_json") or ""))
            self.assertTrue(verify_session(j)["ok"])

            j2 = SessionJournal.create(Path(tmp), label="cli-skip")
            j2.append("session.close", {"reason": "t"})
            rc = cli_main(
                ["--json", "seal", "--session", str(j2.root), "--skip-proofpack"]
            )
            self.assertEqual(rc, 0)

            j3 = SessionJournal.create(Path(tmp), label="mcp-skip")
            j3.append("session.close", {"reason": "t"})
            mcp = _handle_stub(Recorder(j3), "blackbox_seal", {"skip_proofpack": True})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertTrue((mcp.get("proofpack") or {}).get("skipped"))


if __name__ == "__main__":
    unittest.main()
