"""Claims gate + cassette roundtrip."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cassette import export_cassette, import_cassette
from dup_blackbox.claims import assert_claim, evaluate_readiness, write_readiness
from dup_blackbox.cli import main as cli_main
from dup_blackbox.errors import ClaimError
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.mcp_shim import Recorder, _handle_stub
from dup_blackbox.seal import seal_session


class TestClaimsCassette(unittest.TestCase):
    def test_forbidden_claim_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp))
            with self.assertRaises(ClaimError):
                assert_claim(j, "This is PASS for the mission")
            with self.assertRaises(ClaimError):
                assert_claim(j, "soak completed")

    def test_claim_and_readiness_never_ready(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp))
            j.append("mcp.tools.call", {"call_id": "c1", "name": "x", "arguments_digest": digest_payload({})})
            j.append(
                "mcp.tools.result",
                {"call_id": "c1", "name": "x", "is_error": False, "result_digest": digest_payload({})},
            )
            j.append("session.close", {"reason": "t"})
            assert_claim(j, "recorded tool pair for demo.echo")
            seal_session(j)
            ready = evaluate_readiness(j)
            self.assertFalse(ready["ready"])
            self.assertTrue(ready["sealed"])
            self.assertTrue(ready["verify_ok"])
            self.assertEqual(ready.get("schema"), "dup.blackbox.readiness/1")
            html_path = j.root / "readiness.html"
            written = write_readiness(j, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("never mission PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(cli_main(["--json", "readiness", "--session", str(j.root), "--html"]), 0)
            mcp = _handle_stub(Recorder(j), "blackbox_readiness", {"html": True})
            self.assertFalse(mcp.get("ready"))
            self.assertTrue(Path(mcp["written"]).is_file())

    def test_cassette_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            j = SessionJournal.create(base / "src", label="cass")
            j.append("note", {"text": "hello"})
            j.append("session.close", {"reason": "t"})
            cass = base / "out.json"
            exp = export_cassette(j, cass)
            self.assertTrue(exp["ok"])
            self.assertFalse(exp["ready"])
            self.assertEqual(exp.get("format"), "json")
            html_path = base / "cassette.html"
            html = export_cassette(j, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("not PASS", text)
            self.assertEqual(html.get("format"), "html")
            self.assertEqual(
                cli_main(["--json", "cassette-export", "--session", str(j.root), "--html"]),
                0,
            )
            imported = import_cassette(cass, base / "imported")
            chain = imported.verify_chain()
            self.assertTrue(chain["ok"])
            self.assertGreaterEqual(chain["events"], 3)
            from dup_blackbox.errors import BlackBoxError
            from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools

            with self.assertRaises(BlackBoxError):
                import_cassette(html_path, base / "html-import")
            self.assertIn("blackbox_cassette_import", [t["name"] for t in _stub_tools()])
            mcp = _handle_stub(
                Recorder(j),
                "blackbox_cassette_import",
                {"cassette": str(cass), "dest": str(base / "mcp-imported")},
            )
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertEqual(mcp.get("status"), "imported")
            self.assertTrue(Path(mcp["session"]).is_dir())
            mcp_html = _handle_stub(
                Recorder(j),
                "blackbox_cassette_import",
                {"cassette": str(html_path)},
            )
            self.assertFalse(mcp_html.get("ok"))
            self.assertIn("inspection-only", str(mcp_html.get("error") or "").lower())


if __name__ == "__main__":
    unittest.main()
