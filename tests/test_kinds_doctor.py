"""kinds histogram + doctor deep aggregates."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.claims import assert_claim
from dup_blackbox.cli import main as cli_main
from dup_blackbox.doctor import run_doctor
from dup_blackbox.journal import SessionJournal
from dup_blackbox.kinds import build_kinds, write_kinds
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import append_note
from dup_blackbox.seal import seal_session


class TestKindsDoctor(unittest.TestCase):
    def test_kinds_cli_mcp_seal(self) -> None:
        self.assertIn("blackbox_kinds", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="kinds")
            append_note(j, "a")
            append_note(j, "b")
            assert_claim(j, "c")
            data = build_kinds(j)
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertGreaterEqual(data["distinct_kinds"], 2)
            kinds_map = {r["kind"]: r["count"] for r in data["kinds"]}
            self.assertEqual(kinds_map.get("operator.note"), 2)
            self.assertEqual(kinds_map.get("claim.assert"), 1)
            html = write_kinds(j, j.root / "kinds.html", fmt="html", limit=1)
            self.assertEqual(html.get("returned"), 1)
            self.assertIn("ready=false", (j.root / "kinds.html").read_text(encoding="utf-8"))
            rc = cli_main(["--json", "kinds", "--session", str(j.root), "--html"])
            self.assertEqual(rc, 0)
            mcp = _handle_stub(Recorder(j), "blackbox_kinds", {"html": True, "limit": 2})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))

            j.append("session.close", {"reason": "t"})
            seal = seal_session(j, skip_proofpack=True)
            exports = seal.get("exports") or {}
            self.assertTrue((j.root / "kinds.json").is_file())
            self.assertGreaterEqual(int(exports.get("distinct_kinds") or 0), 2)

    def test_doctor_deep_aggregates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = SessionJournal.create(root, label="a")
            append_note(a, "n")
            assert_claim(a, "c")
            a.append(
                "capture.gap",
                {"reason": "x", "note": "", "ready": False, "honesty": "g"},
            )
            b = SessionJournal.create(root, label="b")
            append_note(b, "n2")
            deep = run_doctor(sessions_root=root, deep=True)
            self.assertTrue(deep.get("ok"))
            self.assertFalse(deep.get("ready"))
            d = deep.get("deep") or {}
            self.assertEqual(d.get("sessions"), 2)
            self.assertEqual(d.get("notes"), 2)
            self.assertEqual(d.get("claims"), 1)
            self.assertEqual(d.get("gaps"), 1)
            self.assertGreaterEqual(int(d.get("events") or 0), 4)


if __name__ == "__main__":
    unittest.main()
