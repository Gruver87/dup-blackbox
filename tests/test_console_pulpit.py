"""Console pulpit: loopback Host, scratch map, CSRF marker (never PASS)."""

from __future__ import annotations

import unittest
from pathlib import Path

from dup_blackbox.dashboard.server import loopback_host_header, scratch_map


class ConsolePulpitTests(unittest.TestCase):
    def test_loopback_host_header(self) -> None:
        self.assertTrue(loopback_host_header("127.0.0.1:8765"))
        self.assertTrue(loopback_host_header("localhost"))
        self.assertFalse(loopback_host_header("0.0.0.0:8765"))
        self.assertFalse(loopback_host_header("example.com"))

    def test_scratch_map_never_dup_projects(self) -> None:
        root = Path.home() / ".dup-blackbox" / "sessions"
        m = scratch_map(sessions_root=root)
        self.assertTrue(m.get("ok"))
        self.assertFalse(m.get("ready"))
        self.assertIn("Not DUP_Projects", m.get("note") or "")
        self.assertIn("Not PASS", m.get("note") or "")


if __name__ == "__main__":
    unittest.main()
