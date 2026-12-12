"""SQLite secondary index + query."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.index import default_index_path, query_index, rebuild_index
from dup_blackbox.journal import SessionJournal, digest_payload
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

    def test_query_missing_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nope.sqlite3"
            data = query_index(missing, tool="x")
            self.assertFalse(data["ok"])
            self.assertFalse(data["ready"])


if __name__ == "__main__":
    unittest.main()
