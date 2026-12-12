"""ProofPack bridge is soft-fail-closed when sibling missing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.pack import INCLUDE_NAMES, pack_session
from dup_blackbox.proofpack_bridge import (
    ProofPackBridgeError,
    seal_session_with_proofpack,
    write_proofpack_report,
)
from dup_blackbox.seal import seal_session


class TestProofPackBridge(unittest.TestCase):
    def test_refuse_without_proofpack_on_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp))
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            with mock.patch("dup_blackbox.proofpack_bridge.shutil.which", return_value=None):
                with self.assertRaises(ProofPackBridgeError) as ctx:
                    seal_session_with_proofpack(j)
                self.assertIn("proofpack not on PATH", str(ctx.exception))
                self.assertIn("blackbox_proofpack", [t["name"] for t in _stub_tools()])
                mcp = _handle_stub(Recorder(j), "blackbox_proofpack", {"dry_run": True})
                self.assertFalse(mcp.get("ok"))
                self.assertIn("proofpack not on PATH", str(mcp.get("error") or ""))

    def test_refuse_without_local_seal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp))
            with mock.patch("dup_blackbox.proofpack_bridge.shutil.which", return_value="proofpack"):
                with self.assertRaises(ProofPackBridgeError) as ctx:
                    seal_session_with_proofpack(j)
            self.assertIn("blackbox seal", str(ctx.exception).lower())

    def test_write_proofpack_html_and_pack_include(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="pp-html")
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            note = {
                "ok": True,
                "returncode": 0,
                "cmd": ["proofpack", "seal", "…"],
                "stdout_tail": "dry-run ok",
                "stderr_tail": "",
                "ready": False,
                "honesty": (
                    "ProofPack seal of events.jsonl is a sibling artifact. "
                    "Not PASS, not soak, not authentic. Does not override BlackBox verify."
                ),
            }
            html_path = j.root / "proofpack_bridge.html"
            written = write_proofpack_report(note, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("Not PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertIn("proofpack_bridge.html", INCLUDE_NAMES)

            fake = {
                "ok": True,
                "returncode": 0,
                "cmd": ["proofpack", "seal", "…"],
                "stdout_tail": "mcp",
                "stderr_tail": "",
                "ready": False,
                "honesty": "Not PASS, not soak, not authentic.",
            }
            with mock.patch(
                "dup_blackbox.proofpack_bridge.seal_session_with_proofpack",
                return_value=fake,
            ):
                mcp = _handle_stub(
                    Recorder(j), "blackbox_proofpack", {"dry_run": True, "html": True}
                )
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertTrue(Path(mcp["written"]).is_file())

            (j.root / "proofpack_bridge.json").write_text("{}\n", encoding="utf-8")
            zpath = root / "pp.bbpack.zip"
            packed = pack_session(j, zpath)
            self.assertTrue(packed.get("ok"))
            import zipfile

            with zipfile.ZipFile(zpath, "r") as zf:
                names = set(zf.namelist())
            self.assertIn("proofpack_bridge.html", names)
            self.assertIn("proofpack_bridge.json", names)


if __name__ == "__main__":
    unittest.main()
