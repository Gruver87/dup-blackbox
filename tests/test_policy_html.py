"""Soft rate-limit policy + HTML report."""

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
from dup_blackbox.policy import RateLimiter
from dup_blackbox.report import render_html, write_report


class TestPolicyHtml(unittest.TestCase):
    def test_rate_limiter_soft_refuse(self) -> None:
        lim = RateLimiter(max_calls=2, window_sec=60.0)
        self.assertTrue(lim.allow(now=100.0)["allowed"])
        self.assertTrue(lim.allow(now=100.1)["allowed"])
        denied = lim.allow(now=100.2)
        self.assertFalse(denied["allowed"])
        self.assertFalse(denied["ready"])

    def test_stub_records_policy_refuse(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="rl")
            rec = Recorder(j)
            lim = RateLimiter(max_calls=1, window_sec=60.0)
            reqs = []
            for i in range(2):
                reqs.append(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": i,
                            "method": "tools/call",
                            "params": {"name": "blackbox_doctor", "arguments": {}},
                        }
                    )
                    + "\n"
                )
            buf = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO("".join(reqs))), redirect_stdout(buf):
                serve_stub(rec, limiter=lim, profile="full")
            kinds = [e.kind for e in j.iter_events()]
            self.assertIn("policy.refuse", kinds)
            self.assertIn("refuse: soft rate-limit", buf.getvalue())

    def test_html_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="html")
            j.append("session.close", {"reason": "t"})
            dest = Path(tmp) / "report.html"
            written = write_report(j, dest, fmt="html")
            self.assertTrue(dest.is_file())
            html = dest.read_text(encoding="utf-8")
            self.assertIn("not PASS", html)
            self.assertIn("ready=false", html)
            self.assertEqual(written["format"], "html")
            self.assertIn("Not PASS", render_html(written))


if __name__ == "__main__":
    unittest.main()
