"""Claims gate + cassette roundtrip."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cassette import export_cassette, import_cassette
from dup_blackbox.claims import assert_claim, evaluate_readiness
from dup_blackbox.errors import ClaimError
from dup_blackbox.journal import SessionJournal, digest_payload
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
            imported = import_cassette(cass, base / "imported")
            chain = imported.verify_chain()
            self.assertTrue(chain["ok"])
            self.assertGreaterEqual(chain["events"], 3)


if __name__ == "__main__":
    unittest.main()
