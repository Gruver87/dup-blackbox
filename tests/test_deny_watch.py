"""Tool deny list + watch tail."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, serve_stub
from dup_blackbox.policy import ToolDenyList
from dup_blackbox.watch import iter_new_lines, watch_session


class TestDenyWatch(unittest.TestCase):
    def test_deny_list_patterns(self) -> None:
        deny = ToolDenyList(["evil.*", "exact.tool"])
        self.assertFalse(deny.check("evil.x")["allowed"])
        self.assertFalse(deny.check("exact.tool")["allowed"])
        self.assertTrue(deny.check("blackbox_doctor")["allowed"])

    def test_stub_soft_deny(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="deny")
            rec = Recorder(j)
            deny = ToolDenyList(["blocked.*"])
            req = (
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {"name": "blocked.thing", "arguments": {}},
                    }
                )
                + "\n"
            )
            buf = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO(req)), redirect_stdout(buf):
                serve_stub(rec, deny=deny)
            self.assertIn("tool_deny", buf.getvalue())
            kinds = [e.kind for e in j.iter_events()]
            self.assertIn("policy.refuse", kinds)

    def test_watch_once_backlog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="watch")
            j.append("note", {"text": "a"})
            rows = list(watch_session(j, once=True))
            self.assertGreaterEqual(len(rows), 2)  # session.open + note
            self.assertFalse(rows[0]["ready"])
            lines, off = iter_new_lines(j.root / "events.jsonl", from_offset=0)
            self.assertGreaterEqual(len(lines), 2)
            self.assertGreater(off, 0)

    def test_watch_kind_and_since(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="watch-f")
            from dup_blackbox.notes import append_note

            append_note(j, "n1")
            append_note(j, "n2")
            j.append("session.close", {"reason": "t"})
            notes = list(watch_session(j, once=True, kind="operator.*"))
            self.assertEqual(len(notes), 2)
            self.assertTrue(all(str(r["kind"]).startswith("operator.") for r in notes))
            late = list(watch_session(j, once=True, since_seq=2, max_events=10))
            self.assertTrue(all(int(r["seq"]) > 2 for r in late))
            capped = list(watch_session(j, once=True, kind="operator.note", max_events=1))
            self.assertEqual(len(capped), 1)


if __name__ == "__main__":
    unittest.main()

