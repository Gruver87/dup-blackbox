"""SQLite secondary index + query."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.index import (
    default_index_path,
    query_index,
    rebuild_index,
    write_index_report,
    write_query,
)
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.mcp_shim import Recorder, _handle_stub
from dup_blackbox.seal import seal_session


class TestIndexQuery(unittest.TestCase):
    def test_rebuild_and_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="idx")
            j.append(
                "mcp.tools.call",
                {"call_id": "c9", "name": "demo.echo", "arguments_digest": digest_payload({})},
            )
            j.append(
                "mcp.tools.result",
                {
                    "call_id": "c9",
                    "name": "demo.echo",
                    "is_error": False,
                    "result_digest": digest_payload({"ok": True}),
                },
            )
            j.append("session.close", {"reason": "t"})
            seal_session(j)

            built = rebuild_index(root)
            self.assertTrue(built["ok"])
            self.assertFalse(built["ready"])
            self.assertEqual(built["sessions"], 1)
            self.assertGreaterEqual(built["events"], 4)

            db = default_index_path(root)
            by_tool = query_index(db, tool="demo.echo")
            self.assertTrue(by_tool["ok"])
            self.assertGreaterEqual(by_tool["count"], 2)
            self.assertTrue(all(r["tool_name"] == "demo.echo" for r in by_tool["rows"]))

            by_call = query_index(db, call_id="c9")
            self.assertEqual(by_call["count"], 2)

            by_kind = query_index(db, kind="session.close")
            self.assertEqual(by_kind["count"], 1)
            self.assertEqual(by_kind.get("schema"), "dup.blackbox.query/1")
            html_path = root / "query.html"
            written = write_query(db, html_path, fmt="html", tool="demo.echo")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("Not PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(
                cli_main(["--json", "query", "--dir", str(root), "--tool", "demo.echo", "--html"]),
                0,
            )
            mcp = _handle_stub(Recorder(j), "blackbox_query", {"tool": "demo.echo", "html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertTrue(Path(mcp["written"]).is_file())

    def test_query_missing_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nope.sqlite3"
            data = query_index(missing, tool="x")
            self.assertFalse(data["ok"])
            self.assertFalse(data["ready"])

    def test_index_html_cli_mcp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="idx-html")
            j.append("session.close", {"reason": "t"})
            built = rebuild_index(root)
            html_path = root / "index.html"
            written = write_index_report(built, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("not PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(written.get("schema"), "dup.blackbox.index/1")
            self.assertGreaterEqual(len(written.get("indexed_sessions") or []), 1)
            self.assertEqual(
                cli_main(["--json", "index", "--dir", str(root), "--html"]),
                0,
            )
            mcp = _handle_stub(
                Recorder(j), "blackbox_index", {"mode": "rebuild", "html": True}
            )
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertTrue(Path(mcp["written"]).is_file())


if __name__ == "__main__":
    unittest.main()
