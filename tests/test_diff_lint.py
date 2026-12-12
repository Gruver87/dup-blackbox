"""ReplayDiff + honesty lint."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.honesty_lint import lint_paths, lint_text, write_lint_report
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.mcp_shim import Recorder, _handle_stub
from dup_blackbox.replay_diff import diff_sessions, write_diff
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
            self.assertEqual(delta.get("schema"), "dup.blackbox.diff/1")

            html_path = a.root / "replay_diff.html"
            written = write_diff(a, c, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("not PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(
                cli_main(
                    ["--json", "diff", "--left", str(a.root), "--right", str(c.root), "--html"]
                ),
                0,
            )
            mcp = _handle_stub(
                Recorder(a),
                "blackbox_diff",
                {"other_session": str(c.root), "html": True},
            )
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertTrue(Path(mcp["written"]).is_file())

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
            self.assertEqual(report.get("schema"), "dup.blackbox.lint/1")
            self.assertTrue(any(f["path"].endswith("notes.md") for f in report["findings"]))
            html_path = Path(tmp) / "lint.html"
            written = write_lint_report(report, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("not product PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(
                cli_main(["--json", "lint", str(tmp), "--out", str(Path(tmp) / "lint2.html"), "--html"]),
                1,
            )
            j = SessionJournal.create(Path(tmp) / "sess", label="lint-mcp")
            rec = Recorder(j)
            mcp_bad = _handle_stub(rec, "blackbox_lint", {"text": "Mission PASS after soak"})
            self.assertFalse(mcp_bad.get("ok"))
            self.assertFalse(mcp_bad.get("ready"))
            mcp_good = _handle_stub(
                rec,
                "blackbox_lint",
                {"text": "Seal ≠ PASS / never soak theatre", "html": True},
            )
            self.assertTrue(mcp_good.get("ok"))
            self.assertEqual(mcp_good.get("format"), "html")
            self.assertTrue(Path(mcp_good["written"]).is_file())


if __name__ == "__main__":
    unittest.main()
