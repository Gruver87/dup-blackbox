"""Release Honesty predicate — digests only, never PASS."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.release_honesty import PREDICATE_TYPE, write_release_honesty_bundle


class TestReleaseHonesty(unittest.TestCase):
    def test_bundle_from_fake_dist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp) / "dist"
            dist.mkdir()
            (dist / "dup_blackbox-0.0.0-py3-none-any.whl").write_bytes(b"wheel-bytes")
            (dist / "dup_blackbox-0.0.0.tar.gz").write_bytes(b"sdist-bytes")
            out = Path(tmp) / "release_honesty"
            pred, stmt = write_release_honesty_bundle(dist, out)
            self.assertTrue(pred.is_file())
            self.assertTrue(stmt.is_file())
            body = json.loads(pred.read_text(encoding="utf-8"))
            self.assertEqual(body.get("schema"), "dup.blackbox.release_honesty.v1")
            self.assertFalse(body.get("ready"))
            self.assertIn("PASS", " ".join(body.get("does_not_prove") or []))
            full = json.loads(stmt.read_text(encoding="utf-8"))
            self.assertEqual(full.get("predicateType"), PREDICATE_TYPE)
            self.assertEqual(cli_main(["release-honesty", str(dist), "-o", str(out / "cli")]), 0)
