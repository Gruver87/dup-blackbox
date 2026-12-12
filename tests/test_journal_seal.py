"""Core journal + seal + hole map tests."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.holes import build_hole_map, write_holes
from dup_blackbox.mcp_shim import Recorder, _handle_stub
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.seal import seal_session, verify_session, write_verify


class TestBlackBoxCore(unittest.TestCase):
    def test_hash_chain_and_seal_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="unit", agent="pytest")
            j.append("mcp.tools.call", {"call_id": "c1", "name": "list_decks", "arguments_digest": digest_payload({})})
            j.append(
                "mcp.tools.result",
                {"call_id": "c1", "name": "list_decks", "is_error": False, "result_digest": digest_payload({"decks": []})},
            )
            j.append("session.close", {"reason": "test"})
            chain = j.verify_chain()
            self.assertTrue(chain["ok"])
            self.assertGreaterEqual(chain["events"], 4)
            seal = seal_session(j)
            self.assertFalse(seal["ready"])
            self.assertIn("seal_sha256", seal)
            verified = verify_session(j)
            self.assertTrue(verified["ok"])
            self.assertFalse(verified["ready"])
            self.assertEqual(verified.get("schema"), "dup.blackbox.verify/1")
            html_path = j.root / "verify.html"
            written = write_verify(j, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("not PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(cli_main(["--json", "verify", "--session", str(j.root), "--html"]), 0)
            mcp = _handle_stub(Recorder(j), "blackbox_verify", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertTrue(Path(mcp["written"]).is_file())

    def test_tamper_breaks_chain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="tamper")
            j.append("note", {"text": "hello"})
            lines = j.events_path.read_text(encoding="utf-8").splitlines()
            row = json.loads(lines[-1])
            row["payload"]["text"] = "MUTATED"
            lines[-1] = json.dumps(row)
            j.events_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            with self.assertRaises(Exception):
                j.verify_chain()

    def test_hole_map_never_ready(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp))
            holes = build_hole_map(j)
            self.assertFalse(holes["ready"])
            self.assertIn("still_attackable", holes)
            self.assertGreaterEqual(holes["residual_count"], 1)
            html_path = j.root / "hole_map.html"
            written = write_holes(j, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("not PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(cli_main(["--json", "holes", "--session", str(j.root), "--html"]), 0)
            mcp = _handle_stub(Recorder(j), "blackbox_holes", {"html": True})
            self.assertTrue(mcp.get("ok") is not False)
            self.assertFalse(mcp.get("ready"))
            self.assertTrue(Path(mcp["written"]).is_file())

    def test_unpaired_tool_call_is_contradicted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp))
            j.append("mcp.tools.call", {"call_id": "orphan", "name": "x", "arguments_digest": "abc"})
            holes = build_hole_map(j)
            self.assertEqual(holes["rails"]["tool_pairing"]["status"], "contradicted")
            self.assertFalse(holes["ready"])


if __name__ == "__main__":
    unittest.main()
