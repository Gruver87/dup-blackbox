"""operator.note tag histogram inventory."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.doctor import run_doctor
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import append_note
from dup_blackbox.seal import seal_session
from dup_blackbox.tags import build_tags, write_tags


class TestTags(unittest.TestCase):
    def test_tags_cli_mcp_seal_doctor(self) -> None:
        self.assertIn("blackbox_tags", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="tags")
            append_note(j, "a", tag="ops")
            append_note(j, "b", tag="ops")
            append_note(j, "c", tag="qa")
            append_note(j, "d")  # untagged
            data = build_tags(j)
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertEqual(data["notes"], 4)
            self.assertEqual(data["distinct_tags"], 2)
            self.assertEqual(data["tagged"], 3)
            self.assertEqual(data["untagged"], 1)
            by_tag = {r["tag"]: r["count"] for r in data["tags"]}
            self.assertEqual(by_tag.get("ops"), 2)
            self.assertEqual(by_tag.get("qa"), 1)
            self.assertEqual(by_tag.get("(untagged)"), 1)
            html = write_tags(j, j.root / "tags.html", fmt="html", limit=2)
            self.assertEqual(html.get("returned"), 2)
            self.assertIn("ready=false", (j.root / "tags.html").read_text(encoding="utf-8"))
            rc = cli_main(["--json", "tags", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_tags", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertEqual(mcp.get("distinct_tags"), 2)

            j.append("session.close", {"reason": "t"})
            seal = seal_session(j, skip_proofpack=True)
            exports = seal.get("exports") or {}
            self.assertTrue((j.root / "tags.json").is_file())
            self.assertEqual(exports.get("distinct_tags"), 2)

            deep = run_doctor(sessions_root=root, deep=True)
            d = deep.get("deep") or {}
            self.assertEqual(d.get("distinct_tags"), 2)


if __name__ == "__main__":
    unittest.main()
