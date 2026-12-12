"""Call→result latency inventory."""

from __future__ import annotations

import time
import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.latency import build_latency, write_latency
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.record import record_tool
from dup_blackbox.seal import seal_session


class TestLatency(unittest.TestCase):
    def test_latency_cli_mcp_seal(self) -> None:
        self.assertIn("blackbox_latency", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="lat")
            record_tool(j, phase="call", name="demo", call_id="c1", arguments={})
            time.sleep(0.05)
            record_tool(
                j, phase="result", name="demo", call_id="c1", result={"ok": True}
            )
            record_tool(j, phase="call", name="hang", call_id="c2", arguments={})
            # unmatched call — no latency row

            data = build_latency(j)
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertEqual(data["matched"], 1)
            self.assertGreaterEqual(float(data["latencies"][0]["duration_sec"]), 0.0)
            summary = data["summary"]
            self.assertEqual(summary["count"], 1)
            self.assertIsNotNone(summary["median_sec"])

            html = write_latency(j, j.root / "latency.html", fmt="html")
            self.assertTrue(html.get("written"))
            self.assertIn("ready=false", (j.root / "latency.html").read_text(encoding="utf-8"))
            rc = cli_main(["--json", "latency", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_latency", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertEqual(mcp.get("matched"), 1)

            j.append("session.close", {"reason": "t"})
            seal = seal_session(j, skip_proofpack=True)
            exports = seal.get("exports") or {}
            self.assertTrue((j.root / "latency.json").is_file())
            self.assertEqual(exports.get("latency_count"), 1)
            self.assertIsNotNone(exports.get("latency_median_sec"))


if __name__ == "__main__":
    unittest.main()
