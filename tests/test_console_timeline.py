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
                    headers={"Content-Type": "application/json"},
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
                        {"path": str(j.root), "format": "json", "kind": "operator.note"}
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_json, timeout=5) as resp:
                    body_json = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_json.get("ok"))
                self.assertFalse(body_json.get("ready"))
                self.assertTrue(Path(body_json["written"]).is_file())
            except urllib.error.URLError as exc:
                self.fail(f"console timeline request failed: {exc}")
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
                    headers={"Content-Type": "application/json"},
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
                    headers={"Content-Type": "application/json"},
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
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_v, timeout=5) as resp:
                    body_v = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body_v.get("ok"))
                self.assertFalse(body_v.get("ready"))
                self.assertTrue(Path(body_v["written"]).is_file())

                req_u = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/unpack",
                    data=json.dumps({"pack": str(zpath)}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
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
                    headers={"Content-Type": "application/json"},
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
                    headers={"Content-Type": "application/json"},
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
                    headers={"Content-Type": "application/json"},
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
                    headers={"Content-Type": "application/json"},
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
                    headers={"Content-Type": "application/json"},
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
                    headers={"Content-Type": "application/json"},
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
                    headers={"Content-Type": "application/json"},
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
                        headers={"Content-Type": "application/json"},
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
