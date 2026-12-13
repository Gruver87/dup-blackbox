"""Console /api/timeline export — observation only, never PASS."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from dup_blackbox.dashboard.server import Handler
from dup_blackbox.journal import SessionJournal
from dup_blackbox.notes import append_note


class TestConsoleTimeline(unittest.TestCase):
    def test_api_timeline_writes_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-tl")
            append_note(j, "console export")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/timeline",
                    data=json.dumps({"path": str(j.root), "format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("format"), "html")
                written = Path(body["written"])
                self.assertTrue(written.is_file())
                text = written.read_text(encoding="utf-8")
                self.assertIn("ready=false", text)
                self.assertIn("not PASS", text)

                req_json = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/timeline",
                    data=json.dumps(
                        {
                            "path": str(j.root),
                            "format": "json",
                            "kind": "operator.note",
                            "since_seq": 0,
                            "limit": 5,
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_json, timeout=5) as resp:
                    body_json = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_json.get("ok"))
                self.assertFalse(body_json.get("ready"))
                self.assertTrue(Path(body_json["written"]).is_file())
                events = body_json.get("events") or []
                self.assertTrue(any(e.get("kind") == "operator.note" for e in events))
                filt = body_json.get("filter") or {}
                self.assertEqual(filt.get("kind"), "operator.note")
                self.assertEqual(filt.get("limit"), 5)
            except urllib.error.URLError as exc:
                self.fail(f"console timeline request failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_index_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-idx")
            append_note(j, "index html")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/index",
                    data=json.dumps({"format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("format"), "html")
                written = Path(body["written"])
                self.assertTrue(written.is_file())
                text = written.read_text(encoding="utf-8")
                self.assertIn("ready=false", text)
                self.assertIn("not PASS", text)
            except urllib.error.URLError as exc:
                self.fail(f"console index html failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_redact_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/redact",
                    data=json.dumps(
                        {
                            "payload": {"api_key": "sk-console", "ok": True},
                            "format": "html",
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("format"), "html")
                self.assertEqual((body.get("redacted") or {}).get("api_key"), "[REDACTED]")
                written = Path(body["written"])
                self.assertTrue(written.is_file())
                text = written.read_text(encoding="utf-8")
                self.assertIn("ready=false", text)
                self.assertNotIn("sk-console", text)
            except urllib.error.URLError as exc:
                self.fail(f"console redact html failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_tools_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/tools",
                    data=json.dumps({"format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("format"), "html")
                written = Path(body["written"])
                self.assertTrue(written.is_file())
                text = written.read_text(encoding="utf-8")
                self.assertIn("ready=false", text)
                self.assertIn("not PASS", text)
                self.assertIn("blackbox_proofpack", text)
                names = [t.get("name") for t in (body.get("tools") or [])]
                self.assertIn("blackbox_tools", names)
            except urllib.error.URLError as exc:
                self.fail(f"console tools html failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_seal_pack(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-seal-pack")
            append_note(j, "seal pack")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/seal",
                    data=json.dumps({"path": str(j.root), "pack": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("status"), "sealed")
                pack = body.get("pack") or {}
                self.assertTrue(pack.get("ok"))
                self.assertTrue(Path(pack["path"]).is_file())
            except urllib.error.URLError as exc:
                self.fail(f"console seal+pack failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_policy_lint_proofpack(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-pol")
            append_note(j, "policy lint")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req_p = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/policy",
                    data=json.dumps({"profile": "strict", "format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_p, timeout=5) as resp:
                    body_p = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_p.get("ok"))
                self.assertFalse(body_p.get("ready"))
                self.assertTrue(Path(body_p["written"]).is_file())
                self.assertIn("ready=false", Path(body_p["written"]).read_text(encoding="utf-8"))

                req_l = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/lint",
                    data=json.dumps({"format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_l, timeout=5) as resp:
                    body_l = json.loads(resp.read().decode("utf-8"))
                self.assertIn("written", body_l)
                self.assertFalse(body_l.get("ready"))
                self.assertTrue(Path(body_l["written"]).is_file())

                req_pp = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/proofpack",
                    data=json.dumps({"path": str(j.root), "dry_run": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                try:
                    urllib.request.urlopen(req_pp, timeout=5)
                    # May succeed only if sealed + proofpack present — not required.
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 400)
                    err = json.loads(exc.read().decode("utf-8"))
                    self.assertFalse(err.get("ok"))
                    self.assertFalse(err.get("ready"))
            except urllib.error.URLError as exc:
                self.fail(f"console policy/lint/proofpack failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_watch_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-watch")
            append_note(j, "watch snap")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/watch",
                    data=json.dumps({"path": str(j.root), "format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("format"), "html")
                written = Path(body["written"])
                self.assertTrue(written.is_file())
                text = written.read_text(encoding="utf-8")
                self.assertIn("ready=false", text)
                self.assertIn("not PASS", text)
            except urllib.error.URLError as exc:
                self.fail(f"console watch html failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_query_html(self) -> None:
        from dup_blackbox.index import rebuild_index
        from dup_blackbox.journal import digest_payload

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-q")
            j.append(
                "mcp.tools.call",
                {"call_id": "c1", "name": "demo.echo", "arguments_digest": digest_payload({})},
            )
            j.append(
                "mcp.tools.result",
                {
                    "call_id": "c1",
                    "name": "demo.echo",
                    "is_error": False,
                    "result_digest": digest_payload({"ok": True}),
                },
            )
            rebuild_index(sessions)

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/query",
                    data=json.dumps(
                        {"tool": "demo.echo", "limit": 20, "format": "html"}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("format"), "html")
                written = Path(body["written"])
                self.assertTrue(written.is_file())
                text = written.read_text(encoding="utf-8")
                self.assertIn("ready=false", text)
                self.assertIn("not PASS", text)
            except urllib.error.URLError as exc:
                self.fail(f"console query html failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_init_and_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req_i = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/init",
                    data=json.dumps({"label": "a", "agent": "test"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_i, timeout=5) as resp:
                    body_i = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_i.get("ok"))
                self.assertFalse(body_i.get("ready"))
                left = Path(body_i["session"])
                self.assertTrue(left.is_dir())

                req_i2 = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/init",
                    data=json.dumps({"label": "b"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_i2, timeout=5) as resp:
                    body_i2 = json.loads(resp.read().decode("utf-8"))
                right = Path(body_i2["session"])
                append_note(SessionJournal.open(left), "left note")
                append_note(SessionJournal.open(right), "right note")

                req_d = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/diff",
                    data=json.dumps(
                        {"path": str(left), "other": str(right), "format": "html"}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_d, timeout=5) as resp:
                    body_d = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_d.get("ok"))
                self.assertFalse(body_d.get("ready"))
                self.assertEqual(body_d.get("format"), "html")
                written = Path(body_d["written"])
                self.assertTrue(written.is_file())
                text = written.read_text(encoding="utf-8")
                self.assertIn("ready=false", text)
                self.assertIn("not PASS", text)

                bad = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/diff",
                    data=json.dumps({"path": str(left), "format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                try:
                    urllib.request.urlopen(bad, timeout=5)
                    self.fail("expected missing other refuse")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 400)
            except urllib.error.URLError as exc:
                self.fail(f"console init/diff failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_cassette_import(self) -> None:
        from dup_blackbox.cassette import export_cassette

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-cass")
            append_note(j, "for import")
            j.append("session.close", {"reason": "t"})
            cass = sessions / "cassette.json"
            export_cassette(j, cass)
            html = sessions / "cassette.html"
            export_cassette(j, html, fmt="html")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/cassette-import",
                    data=json.dumps({"cassette": str(cass)}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("status"), "imported")
                self.assertTrue(Path(body["session"]).is_dir())

                bad = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/cassette-import",
                    data=json.dumps({"cassette": str(html)}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                try:
                    urllib.request.urlopen(bad, timeout=5)
                    self.fail("expected HTML cassette refuse")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 400)
                    err = json.loads(exc.read().decode("utf-8"))
                    self.assertFalse(err.get("ok"))
                    self.assertIn("inspection-only", str(err.get("error") or "").lower())
            except urllib.error.URLError as exc:
                self.fail(f"console cassette-import failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_pack_verify_and_unpack(self) -> None:
        from dup_blackbox.pack import pack_session
        from dup_blackbox.seal import seal_session

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-pack")
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            zpath = sessions / f"{j.root.name}.bbpack.zip"
            pack_session(j, zpath)

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req_v = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/pack-verify",
                    data=json.dumps({"pack": str(zpath), "format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_v, timeout=5) as resp:
                    body_v = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_v.get("ok"))
                self.assertFalse(body_v.get("ready"))
                self.assertTrue(Path(body_v["written"]).is_file())

                req_l = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/pack-list",
                    data=json.dumps({"pack": str(zpath), "format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_l, timeout=5) as resp:
                    body_l = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_l.get("ok"))
                self.assertFalse(body_l.get("ready"))
                self.assertGreaterEqual(int(body_l.get("count") or 0), 1)
                self.assertTrue(Path(body_l["written"]).is_file())
                self.assertIn("no digest check", Path(body_l["written"]).read_text(encoding="utf-8"))

                req_u = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/unpack",
                    data=json.dumps({"pack": str(zpath)}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_u, timeout=5) as resp:
                    body_u = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_u.get("ok"))
                self.assertEqual(body_u.get("status"), "unpacked")
                self.assertTrue(Path(body_u["session"]).is_dir())
                self.assertIn("not PASS", str(body_u.get("honesty") or ""))
            except urllib.error.URLError as exc:
                self.fail(f"console pack-verify/unpack failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_close_seal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-close")
            append_note(j, "before close")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/close",
                    data=json.dumps(
                        {"path": str(j.root), "seal": True, "pack": True}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("status"), "sealed")
                self.assertTrue((j.root / "seal.json").is_file())
                pack = body.get("pack") or {}
                self.assertTrue(pack.get("ok"))
                self.assertTrue(Path(pack["path"]).is_file())

                j2 = SessionJournal.create(sessions, label="ui-close-refuse")
                bad = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/close",
                    data=json.dumps({"path": str(j2.root), "pack": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                try:
                    urllib.request.urlopen(bad, timeout=5)
                    self.fail("expected pack-without-seal refuse")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 400)
                    err = json.loads(exc.read().decode("utf-8"))
                    self.assertFalse(err.get("ok"))
            except urllib.error.URLError as exc:
                self.fail(f"console close+seal failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_prune_plan_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-prune")
            j.append("session.close", {"reason": "t"})
            meta = j.read_meta()
            meta["status"] = "closed"
            meta["created_utc"] = "2020-01-01T00:00:00Z"
            j.write_meta(meta)

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/prune",
                    data=json.dumps(
                        {"older_than_days": 1, "format": "html"}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("format"), "html")
                written = Path(body["written"])
                self.assertTrue(written.is_file())
                text = written.read_text(encoding="utf-8")
                self.assertIn("ready=false", text)
                self.assertIn("never PASS", text)

                bad = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/prune",
                    data=json.dumps({"confirm": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                try:
                    urllib.request.urlopen(bad, timeout=5)
                    self.fail("expected confirm refuse")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 400)
                    err = json.loads(exc.read().decode("utf-8"))
                    self.assertFalse(err.get("ok"))
                    self.assertIn("dry-run", str(err.get("error") or "").lower())
            except urllib.error.URLError as exc:
                self.fail(f"console prune plan failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_sessions_export_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-sess")
            append_note(j, "sessions export")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/sessions",
                    data=json.dumps({"deep": True, "format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                self.assertEqual(body.get("format"), "html")
                written = Path(body["written"])
                self.assertTrue(written.is_file())
                text = written.read_text(encoding="utf-8")
                self.assertIn("ready=false", text)
                self.assertIn("not PASS", text)
            except urllib.error.URLError as exc:
                self.fail(f"console sessions export failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_doctor_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-doc")
            append_note(j, "doctor")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/doctor",
                    data=json.dumps({"deep": True, "format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertFalse(body.get("ready"))
                written = Path(body["written"])
                self.assertTrue(written.is_file())
                text = written.read_text(encoding="utf-8")
                self.assertIn("ready=false", text)
                self.assertIn("not PASS", text)

                req_c = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/cassette",
                    data=json.dumps({"path": str(j.root), "format": "html"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                    method="POST",
                )
                with urllib.request.urlopen(req_c, timeout=5) as resp:
                    body_c = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_c.get("ok"))
                self.assertEqual(body_c.get("format"), "html")
                self.assertTrue(Path(body_c["path"]).is_file())
            except urllib.error.URLError as exc:
                self.fail(f"console doctor/cassette request failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_api_holes_and_manifest_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()
            j = SessionJournal.create(sessions, label="ui-holes")
            append_note(j, "holes export")

            Handler.sessions_root = sessions.resolve()
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                for path, key in (("/api/holes", "written"), ("/api/manifest", "written")):
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}{path}",
                        data=json.dumps({"path": str(j.root), "format": "html"}).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-BlackBox-Token": Handler.token},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        body = json.loads(resp.read().decode("utf-8"))
                    self.assertFalse(body.get("ready"))
                    written = Path(body[key])
                    self.assertTrue(written.is_file())
                    text = written.read_text(encoding="utf-8")
                    self.assertIn("ready=false", text)
                    self.assertIn("not PASS", text)
            except urllib.error.URLError as exc:
                self.fail(f"console holes/manifest request failed: {exc}")
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
