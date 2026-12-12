"""Seal auto-writes manifest; close --seal; seal/close --pack."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub
from dup_blackbox.pack import verify_pack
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
            self.assertTrue((j.root / "hole_map.html").is_file())
            self.assertTrue((j.root / "manifest.html").is_file())
            self.assertTrue((j.root / "readiness.html").is_file())
            self.assertTrue((j.root / "readiness.json").is_file())
            self.assertTrue((j.root / "report.html").is_file())
            self.assertTrue((j.root / "report.json").is_file())
            self.assertTrue((j.root / "verify.html").is_file())
            self.assertTrue((j.root / "verify.json").is_file())
            self.assertTrue((j.root / "cassette.json").is_file())
            self.assertTrue((j.root / "cassette.html").is_file())
            self.assertTrue((j.root / "timeline.json").is_file())
            self.assertTrue((j.root / "timeline.html").is_file())
            self.assertTrue((j.root / "notes.json").is_file())
            self.assertTrue((j.root / "notes.html").is_file())
            self.assertTrue((j.root / "gaps.json").is_file())
            self.assertTrue((j.root / "gaps.html").is_file())
            self.assertTrue((j.root / "claims.json").is_file())
            self.assertTrue((j.root / "claims.html").is_file())
            self.assertTrue((j.root / "summary.json").is_file())
            self.assertTrue((j.root / "summary.html").is_file())
            self.assertTrue((j.root / "exports_index.json").is_file())
            self.assertTrue((j.root / "exports_index.html").is_file())
            self.assertTrue((j.root / "proofpack_bridge.json").is_file())
            exports = seal.get("exports") or {}
            self.assertFalse(exports.get("ready"))
            self.assertTrue(exports.get("verify_ok"))
            self.assertEqual(exports.get("notes_count"), 0)
            self.assertEqual(exports.get("gaps_count"), 0)
            self.assertEqual(exports.get("claims_count"), 0)
            self.assertGreaterEqual(int(exports.get("exports_file_count") or 0), 10)
            self.assertIn("hole_map.html", str(exports.get("hole_map_html") or ""))
            self.assertIn("report.html", str(exports.get("report_html") or ""))
            self.assertIn("verify.html", str(exports.get("verify_html") or ""))
            self.assertIn("cassette.json", str(exports.get("cassette_json") or ""))
            self.assertIn("cassette.html", str(exports.get("cassette_html") or ""))
            self.assertIn("timeline.json", str(exports.get("timeline_json") or ""))
            self.assertIn("timeline.html", str(exports.get("timeline_html") or ""))
            self.assertIn("notes.json", str(exports.get("notes_json") or ""))
            self.assertIn("notes.html", str(exports.get("notes_html") or ""))
            self.assertIn("gaps.json", str(exports.get("gaps_json") or ""))
            self.assertIn("gaps.html", str(exports.get("gaps_html") or ""))
            self.assertIn("claims.json", str(exports.get("claims_json") or ""))
            self.assertIn("exports_index.html", str(exports.get("exports_index_html") or ""))
            holes_html = (j.root / "hole_map.html").read_text(encoding="utf-8")
            self.assertIn("ready=false", holes_html)
            ready_html = (j.root / "readiness.html").read_text(encoding="utf-8")
            self.assertIn("ready=false", ready_html)
            report_html = (j.root / "report.html").read_text(encoding="utf-8")
            self.assertIn("ready=false", report_html)
            verify_html = (j.root / "verify.html").read_text(encoding="utf-8")
            self.assertIn("ready=false", verify_html)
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

    def test_seal_pack_cli_and_mcp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="seal-pack")
            j.append("session.close", {"reason": "t"})
            zpath = root / "out.bbpack.zip"
            rc = cli_main(
                ["--json", "seal", "--session", str(j.root), "--pack", "--pack-out", str(zpath)]
            )
            self.assertEqual(rc, 0)
            self.assertTrue(zpath.is_file())
            self.assertTrue(verify_pack(zpath)["ok"])

            j2 = SessionJournal.create(root, label="mcp-pack")
            j2.append("session.close", {"reason": "t"})
            out = _handle_stub(Recorder(j2), "blackbox_seal", {"pack": True})
            self.assertTrue(out.get("ok"))
            self.assertFalse(out.get("ready"))
            pack = out.get("pack") or {}
            self.assertTrue(pack.get("ok"))
            self.assertTrue(Path(pack["path"]).is_file())

    def test_close_pack_requires_seal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="no-seal-pack")
            rc = cli_main(["--json", "close", "--session", str(j.root), "--pack"])
            self.assertEqual(rc, 2)

    def test_mcp_close_seal_pack(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="mcp-close")
            closed = _handle_stub(Recorder(j), "blackbox_close", {"reason": "unit"})
            self.assertTrue(closed.get("ok"))
            self.assertFalse(closed.get("ready"))
            self.assertEqual(closed.get("status"), "closed")

            j2 = SessionJournal.create(root, label="mcp-close-seal")
            sealed = _handle_stub(
                Recorder(j2), "blackbox_close", {"seal": True, "pack": True}
            )
            self.assertTrue(sealed.get("ok"))
            self.assertEqual(sealed.get("status"), "sealed")
            self.assertTrue((j2.root / "seal.json").is_file())
            self.assertTrue((j2.root / "manifest.json").is_file())
            pack = sealed.get("pack") or {}
            self.assertTrue(pack.get("ok"))
            self.assertTrue(Path(pack["path"]).is_file())
            self.assertTrue(verify_pack(Path(pack["path"]))["ok"])

            j3 = SessionJournal.create(root, label="mcp-close-pack-refuse")
            refuse = _handle_stub(Recorder(j3), "blackbox_close", {"pack": True})
            self.assertFalse(refuse.get("ok"))
            self.assertIn("seal", str(refuse.get("error") or "").lower())


if __name__ == "__main__":
    unittest.main()

