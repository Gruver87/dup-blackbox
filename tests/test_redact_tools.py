"""Secret redaction + tools listing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.mcp_shim import _stub_tools
from dup_blackbox.redact import REDACTED, digest_safe_payload, redact_for_digest


class TestRedactTools(unittest.TestCase):
    def test_redact_secret_keys(self) -> None:
        raw = {"msg": "hi", "api_key": "sk-live-secret", "nested": {"password": "x", "n": 1}}
        cleaned = redact_for_digest(raw)
        self.assertEqual(cleaned["msg"], "hi")
        self.assertEqual(cleaned["api_key"], REDACTED)
        self.assertEqual(cleaned["nested"]["password"], REDACTED)
        self.assertEqual(cleaned["nested"]["n"], 1)
        self.assertNotEqual(digest_safe_payload(raw), digest_payload(raw))
        self.assertEqual(digest_safe_payload(raw), digest_payload(cleaned))

    def test_cli_style_tool_digest_hides_secret(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="redact")
            # Distinctive value — short hex-like tokens can collide with event_hash text.
            secret = "sk-test-SECRET-VALUE-9f3a"
            dig = digest_safe_payload({"token": secret, "ok": True})
            j.append(
                "mcp.tools.call",
                {"call_id": "c1", "name": "demo", "arguments_digest": dig},
            )
            ev = list(j.iter_events())[-1]
            self.assertEqual(ev.payload["arguments_digest"], dig)
            # Raw secret must not appear in journal line.
            text = (j.root / "events.jsonl").read_text(encoding="utf-8")
            self.assertNotIn(secret, text)
            self.assertNotIn('"token"', text)

    def test_stub_tools_nonempty(self) -> None:
        tools = _stub_tools()
        names = {t["name"] for t in tools}
        self.assertIn("blackbox_doctor", names)
        self.assertIn("blackbox_pack", names)
        self.assertGreaterEqual(len(tools), 10)


if __name__ == "__main__":
    unittest.main()
