"""capture.gap recording + readiness honesty."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.claims import evaluate_readiness
from dup_blackbox.holes import build_hole_map
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub


class TestCaptureGap(unittest.TestCase):
    def test_no_gap_stays_unavailable_not_satisfied(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="no-gap")
            j.append("note", {"text": "quiet session"})
            holes = build_hole_map(j)
            self.assertEqual(
                holes["rails"]["capture_continuity"]["status"], "unavailable"
            )
            self.assertNotEqual(
                holes["rails"]["capture_continuity"]["status"], "satisfied"
            )
            self.assertFalse(holes["ready"])

    def test_gap_contradicts_continuity_and_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="gap")
            j.append(
                "capture.gap",
                {"reason": "upstream MCP restart", "note": "", "ready": False},
            )
            holes = build_hole_map(j)
            self.assertEqual(holes["rails"]["capture_continuity"]["status"], "contradicted")
            self.assertFalse(holes["ready"])
            ready = evaluate_readiness(j)
            self.assertFalse(ready["ready"])
            self.assertEqual(ready["capture_gaps"], 1)
            self.assertTrue(any("capture.gap" in m for m in ready["missing_for_human_review"]))

    def test_mcp_gap_tool(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="gap-mcp")
            rec = Recorder(j)
            bad = _handle_stub(rec, "blackbox_gap", {})
            self.assertFalse(bad.get("ok"))
            ok = _handle_stub(rec, "blackbox_gap", {"reason": "stdio drop"})
            self.assertTrue(ok.get("ok"))
            self.assertFalse(ok.get("ready"))
            kinds = [e.kind for e in j.iter_events()]
            self.assertIn("capture.gap", kinds)


if __name__ == "__main__":
    unittest.main()
