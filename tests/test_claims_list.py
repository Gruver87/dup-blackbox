"""claim.assert inventory list/export + seal exports index/proofpack soft."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.claims import assert_claim, list_claims, write_claims
from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.seal import seal_session, verify_session


class TestClaimsList(unittest.TestCase):
    def test_list_export_cli_mcp(self) -> None:
        self.assertIn("blackbox_claims", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="claims-list")
            assert_claim(j, "observed tool restart")
            assert_claim(j, "second claim")
            listed = list_claims(j)
            self.assertTrue(listed["ok"])
            self.assertFalse(listed["ready"])
            self.assertEqual(listed["matched"], 2)
            html = write_claims(j, j.root / "claims.html", fmt="html", limit=1)
            self.assertEqual(html.get("returned"), 1)
            self.assertIn("ready=false", (j.root / "claims.html").read_text(encoding="utf-8"))
            rc = cli_main(["--json", "claims", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_claims", {"html": True, "limit": 1})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertEqual(mcp.get("returned"), 1)

    def test_seal_batch_exports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="seal-batch")
            assert_claim(j, "batch claim")
            j.append("session.close", {"reason": "t"})
            seal = seal_session(j)
            self.assertFalse(seal.get("ready"))
            exports = seal.get("exports") or {}
            self.assertEqual(exports.get("claims_count"), 1)
            self.assertTrue((j.root / "claims.json").is_file())
            self.assertTrue((j.root / "claims.html").is_file())
            self.assertTrue((j.root / "exports_index.json").is_file())
            self.assertTrue((j.root / "exports_index.html").is_file())
            self.assertTrue((j.root / "proofpack_bridge.json").is_file())
            self.assertTrue((j.root / "proofpack_bridge.html").is_file())
            self.assertIn("exports_index.html", str(exports.get("exports_index_html") or ""))
            self.assertGreaterEqual(int(exports.get("exports_file_count") or 0), 10)
            pp = seal.get("proofpack") or {}
            self.assertFalse(pp.get("ready"))
            self.assertTrue(pp.get("dry_run"))
            # Sibling usually missing in CI — refuse is ok; seal must still verify.
            self.assertTrue(verify_session(j)["ok"])
            idx = (j.root / "exports_index.html").read_text(encoding="utf-8")
            self.assertIn("ready=false", idx)


if __name__ == "__main__":
    unittest.main()
