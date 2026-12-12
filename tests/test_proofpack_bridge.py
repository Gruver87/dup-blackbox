"""ProofPack bridge is soft-fail-closed when sibling missing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.proofpack_bridge import ProofPackBridgeError, seal_session_with_proofpack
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


if __name__ == "__main__":
    unittest.main()
