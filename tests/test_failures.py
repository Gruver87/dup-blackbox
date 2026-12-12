"""Observed failure inventory (tool is_error + *.error)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.doctor import run_doctor
from dup_blackbox.failures import build_failures, write_failures
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.record import record_tool
from dup_blackbox.seal import seal_session


class TestFailures(unittest.TestCase):
    def test_failures_cli_mcp_seal_doctor(self) -> None:
        self.assertIn("blackbox_failures", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="fail")
            record_tool(j, phase="call", name="demo", call_id="c1", arguments={})
            record_tool(
                j,
                phase="result",
                name="demo",
                call_id="c1",
                result={"e": 1},
                is_error=True,
            )
            record_tool(j, phase="call", name="ok", call_id="c2", arguments={})
            record_tool(
                j, phase="result", name="ok", call_id="c2", result={"ok": True}
            )
            j.append("agent.error", {"message": "boom"})
            data = build_failures(j)
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertEqual(data["matched"], 2)
            self.assertEqual(data["tool_errors"], 1)
            self.assertEqual(data["kind_errors"], 1)
            sources = {r["source"] for r in data["failures"]}
            self.assertEqual(sources, {"tool_is_error", "kind_error"})
            html = write_failures(j, j.root / "failures.html", fmt="html")
            self.assertTrue(html.get("written"))
            self.assertIn("ready=false", (j.root / "failures.html").read_text(encoding="utf-8"))
            rc = cli_main(["--json", "failures", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_failures", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertEqual(mcp.get("matched"), 2)

            j.append("session.close", {"reason": "t"})
            seal = seal_session(j, skip_proofpack=True)
            exports = seal.get("exports") or {}
            self.assertTrue((j.root / "failures.json").is_file())
            self.assertEqual(exports.get("failures_count"), 2)

            deep = run_doctor(sessions_root=root, deep=True)
            d = deep.get("deep") or {}
            self.assertEqual(d.get("failures"), 2)


if __name__ == "__main__":
    unittest.main()
