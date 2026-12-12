"""Seal auto-writes manifest; close --seal."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.seal import seal_session, verify_session


class TestSealManifestClose(unittest.TestCase):
    def test_seal_writes_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="man-seal")
            j.append("session.close", {"reason": "t"})
            seal = seal_session(j)
            self.assertFalse(seal.get("ready"))
            man_path = j.root / "manifest.json"
            self.assertTrue(man_path.is_file())
            self.assertTrue((seal.get("manifest") or {}).get("path"))
            v = verify_session(j)
            self.assertTrue(v["ok"])

    def test_close_seal_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="close-seal")
            rc = cli_main(["--json", "close", "--session", str(j.root), "--seal"])
            self.assertEqual(rc, 0)
            meta = j.read_meta()
            self.assertEqual(meta.get("status"), "sealed")
            self.assertTrue((j.root / "seal.json").is_file())
            self.assertTrue((j.root / "manifest.json").is_file())
            self.assertTrue(verify_session(j)["ok"])


if __name__ == "__main__":
    unittest.main()
