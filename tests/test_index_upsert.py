"""Incremental SQLite index upsert."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.index import default_index_path, query_index, rebuild_index, upsert_session
from dup_blackbox.journal import SessionJournal, digest_payload


class TestIndexUpsert(unittest.TestCase):
    def test_upsert_then_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = SessionJournal.create(root, label="a")
            a.append(
                "mcp.tools.call",
                {"call_id": "c1", "name": "demo.echo", "arguments_digest": digest_payload({})},
            )
            a.append(
                "mcp.tools.result",
                {
                    "call_id": "c1",
                    "name": "demo.echo",
                    "is_error": False,
                    "result_digest": digest_payload({"ok": True}),
                },
            )
            # Full rebuild first
            rebuild_index(root)
            b = SessionJournal.create(root, label="b")
            b.append(
                "mcp.tools.call",
                {"call_id": "c2", "name": "demo.other", "arguments_digest": digest_payload({})},
            )
            up = upsert_session(b)
            self.assertTrue(up["ok"])
            self.assertEqual(up["mode"], "upsert")
            self.assertFalse(up["ready"])
            q = query_index(default_index_path(root), tool="demo.other")
            self.assertGreaterEqual(q["count"], 1)
            # Re-upsert same session should not duplicate
            upsert_session(b)
            q2 = query_index(default_index_path(root), tool="demo.other")
            self.assertEqual(q2["count"], q["count"])


if __name__ == "__main__":
    unittest.main()
