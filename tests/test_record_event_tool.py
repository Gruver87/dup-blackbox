"""Manual event/tool recording — CLI/MCP/console parity."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.dashboard.server import Handler
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.record import append_event, record_tool
from dup_blackbox.redact import REDACTED, digest_safe_payload


class TestRecordEventTool(unittest.TestCase):
    def test_append_event_and_tool_cli_mcp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="rec")
            ev = append_event(j, "operator.custom", payload={"n": 1}, digest_of={"x": 2})
            self.assertTrue(ev["ok"])
            self.assertFalse(ev["ready"])
            self.assertEqual(ev["kind"], "operator.custom")
            self.assertIn("digest", list(j.iter_events())[-1].payload)

            call = record_tool(
                j,
                phase="call",
                name="demo.echo",
                call_id="c42",
                arguments={"api_key": "sk-secret", "ok": True},
            )
            self.assertTrue(call["ok"])
            self.assertEqual(call["call_id"], "c42")
            dig = digest_safe_payload({"api_key": "sk-secret", "ok": True})
            last = list(j.iter_events())[-1]
            self.assertEqual(last.kind, "mcp.tools.call")
            self.assertEqual(last.payload["arguments_digest"], dig)
            text = (j.root / "events.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("sk-secret", text)

            res = record_tool(
                j, phase="result", name="demo.echo", call_id="c42", result={"ok": True}
            )
            self.assertEqual(res["phase"], "result")

            self.assertEqual(
                cli_main(
                    [
                        "--json",
                        "event",
                        "--session",
                        str(j.root),
                        "--kind",
                        "operator.cli",
                        "--payload",
                        '{"a":1}',
                    ]
                ),
                0,
            )
            self.assertEqual(
                cli_main(
                    [
                        "--json",
                        "tool",
                        "--session",
                        str(j.root),
                        "--phase",
                        "call",
                        "--name",
                        "cli.tool",
                        "--arguments",
                        '{"token":"nope"}',
                    ]
                ),
                0,
            )

            names = {t["name"] for t in _stub_tools()}
            self.assertIn("blackbox_event", names)
            self.assertIn("blackbox_tool", names)
            mcp_e = _handle_stub(
                Recorder(j), "blackbox_event", {"kind": "operator.mcp", "payload": {"z": 9}}
            )
            self.assertTrue(mcp_e.get("ok"))
            self.assertFalse(mcp_e.get("ready"))
            mcp_t = _handle_stub(
                Recorder(j),
                "blackbox_tool",
                {"phase": "call", "name": "mcp.demo", "arguments": {"password": "x"}},
            )
            self.assertTrue(mcp_t.get("ok"))
            self.assertEqual(mcp_t.get("name"), "mcp.demo")
            # Ensure redaction helper still maps password keys.
            self.assertEqual(
                digest_safe_payload({"password": "x"}),
                digest_safe_payload({"password": REDACTED}),
            )

    def test_console_event_tool(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sessions = Path(tmp) / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-rec")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req_e = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/event",
                    data=json.dumps(
                        {"path": str(j.root), "kind": "operator.ui", "payload": {"k": 1}}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_e, timeout=5) as resp:
                    body_e = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_e.get("ok"))
                self.assertFalse(body_e.get("ready"))

                req_t = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/tool",
                    data=json.dumps(
                        {
                            "path": str(j.root),
                            "phase": "call",
                            "name": "ui.echo",
                            "arguments": {"ok": True},
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_t, timeout=5) as resp:
                    body_t = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_t.get("ok"))
                self.assertEqual(body_t.get("name"), "ui.echo")

                bad = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/tool",
                    data=json.dumps(
                        {"path": str(j.root), "phase": "nope", "name": "x"}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                try:
                    urllib.request.urlopen(bad, timeout=5)
                    self.fail("expected phase refuse")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 400)
                    err = json.loads(exc.read().decode("utf-8"))
                    self.assertFalse(err.get("ok"))
            except urllib.error.URLError as exc:
                self.fail(f"console event/tool failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
