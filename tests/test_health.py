"""Health liveness report — shallow counts, never PASS."""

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
from dup_blackbox.doctor import run_health, write_health
from dup_blackbox.journal import SessionJournal
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.notes import append_note


class TestHealth(unittest.TestCase):
    def test_health_cli_mcp_console(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="health")
            append_note(j, "health note", tag="ops")

            data = run_health(sessions_root=sessions)
            self.assertTrue(data["ok"])
            self.assertFalse(data["ready"])
            self.assertEqual(data.get("schema"), "dup.blackbox.health/1")
            self.assertEqual(data.get("sessions"), 1)
            self.assertGreaterEqual(int(data.get("tools") or 0), 10)
            self.assertIn("default", data.get("policy_profiles") or [])

            html_path = sessions / "health.html"
            written = write_health(sessions, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("Not PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(
                cli_main(["--json", "health", "--dir", str(sessions), "--html"]),
                0,
            )
            self.assertIn("blackbox_health", {t["name"] for t in _stub_tools()})
            mcp = _handle_stub(Recorder(j), "blackbox_health", {"html": True})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            self.assertTrue(Path(mcp["written"]).is_file())

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/health", timeout=5
                ) as resp:
                    body_get = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_get.get("ok"))
                self.assertEqual(body_get.get("sessions"), 1)

                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/health",
                    data=json.dumps({"format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertTrue(Path(body["written"]).is_file())

                req_n = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/note",
                    data=json.dumps(
                        {"path": str(j.root), "text": "tagged", "tag": "console"}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_n, timeout=5) as resp:
                    body_n = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_n.get("ok"))
                self.assertEqual(body_n.get("tag"), "console")

                req_s = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/sessions",
                    data=json.dumps(
                        {"deep": True, "format": "html", "status": "recording"}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_s, timeout=5) as resp:
                    body_s = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_s.get("ok"))
                self.assertTrue(Path(body_s["written"]).is_file())
            except urllib.error.URLError as exc:
                self.fail(f"console health/note/sessions failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
