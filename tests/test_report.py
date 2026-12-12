"""Session report + seal --reindex."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.index import default_index_path, query_index, rebuild_index
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.mcp_shim import Recorder, _handle_stub
from dup_blackbox.report import build_report, write_report
from dup_blackbox.seal import seal_session


class TestReport(unittest.TestCase):
    def test_report_never_ready(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="rep")
            j.append(
                "mcp.tools.call",
                {"call_id": "c1", "name": "demo.echo", "arguments_digest": digest_payload({})},
            )
            j.append(
                "mcp.tools.result",
                {
                    "call_id": "c1",
                    "name": "demo.echo",
                    "is_error": False,
                    "result_digest": digest_payload({"ok": True}),
                },
            )
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            report = build_report(j)
            self.assertTrue(report["ok"])
            self.assertFalse(report["ready"])
            self.assertEqual(report["schema"], "dup.blackbox.report/1")
            self.assertIn("demo.echo", report["tools"])
            out = root / "report.json"
            written = write_report(j, out)
            self.assertTrue(out.is_file())
            self.assertEqual(written["path"], str(out.resolve()))

    def test_mcp_report_and_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            a = SessionJournal.create(base, label="a")
            a.append("note", {"text": "x"})
            b = SessionJournal.create(base, label="b")
            b.append("note", {"text": "x"})
            rec = Recorder(a)
            rep = _handle_stub(rec, "blackbox_report")
            self.assertFalse(rep.get("ready"))
            delta = _handle_stub(rec, "blackbox_diff", {"other_session": str(b.root)})
            self.assertTrue(delta.get("ok"))
            self.assertFalse(delta.get("ready"))
            self.assertIn("identical", delta)

    def test_seal_reindex_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="idx")
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            built = rebuild_index(root)
            self.assertTrue(built["ok"])
            q = query_index(default_index_path(root), kind="session.close")
            self.assertGreaterEqual(q["count"], 1)


if __name__ == "__main__":
    unittest.main()
