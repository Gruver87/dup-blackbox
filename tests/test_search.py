"""Journal substring search."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import append_note
from dup_blackbox.record import record_tool
from dup_blackbox.search import SearchError, build_search, write_search


class TestSearch(unittest.TestCase):
    def test_search_cli_mcp_refuse(self) -> None:
        self.assertIn("blackbox_search", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="search")
            append_note(j, "needle in haystack", tag="ops")
            record_tool(j, phase="call", name="demo", call_id="c1", arguments={"x": 1})
            record_tool(
                j, phase="result", name="demo", call_id="c1", result={"ok": True}
            )

            hits = build_search(j, "needle")
            self.assertTrue(hits["ok"])
            self.assertFalse(hits["ready"])
            self.assertGreaterEqual(hits["matched"], 1)
            self.assertTrue(any("payload" in (h.get("where") or []) for h in hits["hits"]))

            kind_hits = build_search(j, "operator", kind="operator.note")
            self.assertGreaterEqual(kind_hits["matched"], 1)

            miss = build_search(j, "zzzz-no-such")
            self.assertEqual(miss["matched"], 0)

            with self.assertRaises(SearchError):
                build_search(j, "")

            html = write_search(j, j.root / "search.html", "demo", fmt="html")
            self.assertTrue(html.get("written"))
            self.assertIn("ready=false", (j.root / "search.html").read_text(encoding="utf-8"))
            rc = cli_main(
                ["--json", "search", "--session", str(j.root), "--query", "demo", "--html"]
            )
            self.assertEqual(rc, 0)
            mcp = _handle_stub(
                Recorder(j), "blackbox_search", {"query": "needle", "html": True}
            )
            self.assertTrue(mcp.get("ok"))
            self.assertGreaterEqual(int(mcp.get("matched") or 0), 1)
            refuse = _handle_stub(Recorder(j), "blackbox_search", {"query": ""})
            self.assertFalse(refuse.get("ok"))


if __name__ == "__main__":
    unittest.main()
