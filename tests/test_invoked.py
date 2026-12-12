"""Invoked tool-name histogram inventory."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.doctor import run_doctor
from dup_blackbox.exports_index import build_exports_index
from dup_blackbox.invoked import build_invoked, write_invoked
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.record import record_tool
from dup_blackbox.seal import seal_session


class TestInvoked(unittest.TestCase):
    def test_invoked_cli_mcp_seal_doctor(self) -> None:
        self.assertIn("blackbox_invoked", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="inv")
            record_tool(j, phase="call", name="alpha", call_id="c1", arguments={})
            record_tool(
                j, phase="result", name="alpha", call_id="c1", result={"ok": True}
            )
            record_tool(j, phase="call", name="beta", call_id="c2", arguments={})
            record_tool(
                j,
                phase="result",
                name="beta",
                call_id="c2",
                result={"e": 1},
                is_error=True,
            )
            record_tool(j, phase="call", name="alpha", call_id="c3", arguments={})
            data = build_invoked(j)
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertEqual(data["distinct_tools"], 2)
            by_name = {r["name"]: r for r in data["invoked"]}
            self.assertEqual(by_name["alpha"]["calls"], 2)
            self.assertEqual(by_name["alpha"]["results"], 1)
            self.assertEqual(by_name["beta"]["errors"], 1)
            html = write_invoked(j, j.root / "invoked.html", fmt="html", limit=1)
            self.assertEqual(html.get("returned"), 1)
            self.assertIn("ready=false", (j.root / "invoked.html").read_text(encoding="utf-8"))
            rc = cli_main(["--json", "invoked", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_invoked", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertEqual(mcp.get("distinct_tools"), 2)

            j.append("session.close", {"reason": "t"})
            seal = seal_session(j, skip_proofpack=True)
            exports = seal.get("exports") or {}
            self.assertTrue((j.root / "invoked.json").is_file())
            self.assertEqual(exports.get("distinct_tools"), 2)

            # Numeric inventory fields must land in counts, not files.
            idx = build_exports_index(exports, session_id="x", path=str(j.root))
            counts = idx.get("counts") or {}
            self.assertIn("distinct_tools", counts)
            self.assertEqual(counts.get("distinct_tools"), 2)
            for f in idx.get("files") or []:
                self.assertFalse(str(f.get("key") or "").startswith("distinct_"))

            deep = run_doctor(sessions_root=root, deep=True)
            d = deep.get("deep") or {}
            self.assertEqual(d.get("distinct_tools"), 2)


if __name__ == "__main__":
    unittest.main()
