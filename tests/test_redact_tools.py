"""Secret redaction + tools listing."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.redact import (
    REDACTED,
    digest_safe_payload,
    preview_redact,
    redact_for_digest,
    write_redact_report,
)
from dup_blackbox.tools_catalog import build_tools_catalog, write_tools_catalog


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

    def test_redact_preview_cli_mcp(self) -> None:
        raw = {"msg": "hi", "api_key": "sk-preview-only", "nested": {"token": "x"}}
        data = preview_redact(raw)
        self.assertTrue(data["ok"])
        self.assertFalse(data["ready"])
        self.assertEqual(data.get("schema"), "dup.blackbox.redact/1")
        self.assertEqual(data["redacted"]["api_key"], REDACTED)
        self.assertEqual(data["redacted"]["nested"]["token"], REDACTED)
        self.assertNotIn("sk-preview-only", json.dumps(data["redacted"]))
        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "redact.html"
            written = write_redact_report(data, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("≠ PASS", text)
            self.assertIn("[REDACTED]", text)
            self.assertNotIn("sk-preview-only", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(
                cli_main(
                    [
                        "--json",
                        "redact",
                        "--json-in",
                        '{"password":"nope","n":1}',
                        "--html",
                        "--out",
                        str(html_path),
                    ]
                ),
                0,
            )
            j = SessionJournal.create(Path(tmp) / "sess", label="redact-mcp")
            mcp = _handle_stub(
                Recorder(j),
                "blackbox_redact",
                {"payload": {"authorization": "Bearer x", "ok": True}, "html": True},
            )
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertEqual(mcp["redacted"]["authorization"], REDACTED)
            self.assertTrue(Path(mcp["written"]).is_file())
            self.assertIn("blackbox_redact", {t["name"] for t in _stub_tools()})

    def test_stub_tools_nonempty(self) -> None:
        tools = _stub_tools()
        names = {t["name"] for t in tools}
        self.assertIn("blackbox_doctor", names)
        self.assertIn("blackbox_pack", names)
        self.assertIn("blackbox_cassette", names)
        self.assertIn("blackbox_report", names)
        self.assertIn("blackbox_lint", names)
        self.assertIn("blackbox_tools", names)
        self.assertGreaterEqual(len(tools), 10)
        catalog = build_tools_catalog()
        self.assertEqual(catalog.get("schema"), "dup.blackbox.tools/1")
        self.assertFalse(catalog["ready"])
        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "tools.html"
            written = write_tools_catalog(html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("≠ PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(
                cli_main(["--json", "tools", "--html", "--out", str(html_path)]),
                0,
            )
            j = SessionJournal.create(Path(tmp) / "sess", label="tools-mcp")
            mcp = _handle_stub(Recorder(j), "blackbox_tools", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertEqual(mcp.get("format"), "html")
            self.assertTrue(Path(mcp["written"]).is_file())
            self.assertIn("blackbox_tools", {t["name"] for t in (mcp.get("tools") or [])})


if __name__ == "__main__":
    unittest.main()
