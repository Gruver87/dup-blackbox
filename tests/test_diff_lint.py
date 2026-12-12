"""ReplayDiff + honesty lint."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.honesty_lint import lint_paths, lint_text
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.replay_diff import diff_sessions
from dup_blackbox.seal import seal_session


class TestDiffLint(unittest.TestCase):
    def _pair(self, root: Path, label: str, *, err: bool = False) -> SessionJournal:
        j = SessionJournal.create(root / label, label=label)
        j.append(
            "mcp.tools.call",
            {"call_id": "c1", "name": "demo.echo", "arguments_digest": digest_payload({"x": 1})},
        )
        j.append(
            "mcp.tools.result",
            {
                "call_id": "c1",
                "name": "demo.echo",
                "is_error": err,
                "result_digest": digest_payload({"ok": not err}),
            },
        )
        j.append("session.close", {"reason": "t"})
        seal_session(j)
        return j

    def test_diff_identical_and_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            a = self._pair(base, "a")
            b = self._pair(base, "b")
            same = diff_sessions(a, b)
            self.assertTrue(same["ok"])
            self.assertFalse(same["ready"])
            self.assertTrue(same["identical"])
            self.assertTrue(same["kinds"]["sequence_equal"])

            c = SessionJournal.create(base / "c", label="c")
            c.append(
                "mcp.tools.call",
                {"call_id": "c1", "name": "demo.echo", "arguments_digest": digest_payload({"x": 99})},
            )
            c.append(
                "mcp.tools.result",
                {
                    "call_id": "c1",
                    "name": "demo.echo",
                    "is_error": False,
                    "result_digest": digest_payload({"ok": True}),
                },
            )
            c.append("session.close", {"reason": "t"})
            seal_session(c)
            delta = diff_sessions(a, c)
            self.assertFalse(delta["identical"])
            self.assertGreaterEqual(len(delta["tools"]["digest_mismatches"]), 1)

    def test_lint_bans_and_allows_honesty(self) -> None:
        bad = lint_text("Mission PASS after soak")
        self.assertGreaterEqual(len(bad), 1)
        good = lint_text("Seal ≠ PASS / never soak theatre")
        self.assertEqual(good, [])

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "notes.md"
            p.write_text("# Notes\nThis is PASS language\n", encoding="utf-8")
            ok_doc = Path(tmp) / "ok.md"
            ok_doc.write_text("Honesty: never PASS / not soak.\n", encoding="utf-8")
            report = lint_paths([Path(tmp)])
            self.assertFalse(report["ok"])
            self.assertFalse(report["ready"])
            self.assertTrue(any(f["path"].endswith("notes.md") for f in report["findings"]))


if __name__ == "__main__":
    unittest.main()
