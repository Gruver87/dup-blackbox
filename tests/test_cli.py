"""CLI smoke."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main


class TestCli(unittest.TestCase):
    def test_init_tool_close_holes_seal_verify(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            rc = main(["--json", "init", "--dir", str(base), "--label", "cli"])
            self.assertEqual(rc, 0)
            # find session
            sessions = [p for p in base.iterdir() if p.is_dir()]
            self.assertEqual(len(sessions), 1)
            session = str(sessions[0])
            self.assertEqual(
                main(["--json", "tool", "--session", session, "--phase", "call", "--name", "demo", "--call-id", "c1"]),
                0,
            )
            self.assertEqual(
                main(
                    [
                        "--json",
                        "tool",
                        "--session",
                        session,
                        "--phase",
                        "result",
                        "--name",
                        "demo",
                        "--call-id",
                        "c1",
                        "--result",
                        "{\"ok\":true}",
                    ]
                ),
                0,
            )
            self.assertEqual(main(["--json", "close", "--session", session]), 0)
            self.assertEqual(main(["--json", "holes", "--session", session]), 0)
            self.assertEqual(main(["--json", "seal", "--session", session]), 0)
            self.assertEqual(main(["--json", "verify", "--session", session]), 0)


if __name__ == "__main__":
    unittest.main()
