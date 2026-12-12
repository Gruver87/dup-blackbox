"""pack/unpack/pack-verify + prune dry-run."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from dup_blackbox.cli import main as cli_main
from dup_blackbox.errors import BlackBoxError
from dup_blackbox.journal import SessionJournal, digest_payload
from dup_blackbox.manifest import write_manifest
from dup_blackbox.mcp_shim import Recorder, _handle_stub, _stub_tools
from dup_blackbox.pack import (
    list_pack,
    pack_session,
    unpack_session,
    verify_pack,
    write_pack_list,
    write_pack_verify,
)
from dup_blackbox.prune import apply_prune, plan_prune, write_prune_plan
from dup_blackbox.seal import seal_session, verify_session


class TestPackPrune(unittest.TestCase):
    def test_pack_unpack_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            j = SessionJournal.create(base / "src", label="pack")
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
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            write_manifest(j, j.root / "manifest.json")
            zpath = base / "sess.bbpack.zip"
            packed = pack_session(j, zpath)
            self.assertTrue(packed["ok"])
            self.assertFalse(packed["ready"])
            self.assertTrue(zpath.is_file())
            self.assertEqual(packed.get("recipient_html"), "verify_offline.html")
            with zipfile.ZipFile(zpath, "r") as zf:
                self.assertIn("verify_offline.html", zf.namelist())
                html_inside = zf.read("verify_offline.html").decode("utf-8")
            self.assertIn("Browser SHA-256 check only", html_inside)
            self.assertIn("never PASS", html_inside)
            sibling = Path(str(packed.get("recipient_html_sibling") or ""))
            self.assertTrue(sibling.is_file())
            self.assertIn("Web Crypto", sibling.read_text(encoding="utf-8"))

            checked = verify_pack(zpath)
            self.assertTrue(checked["ok"])
            self.assertFalse(checked["ready"])
            self.assertGreaterEqual(checked["checked"], 3)
            self.assertEqual(checked.get("schema"), "dup.blackbox.pack_verify/1")
            html_path = base / "sess.bbpack.zip.pack-verify.html"
            written = write_pack_verify(zpath, html_path, fmt="html")
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("not PASS", text)
            self.assertEqual(written.get("format"), "html")

            listed = list_pack(zpath)
            self.assertTrue(listed["ok"])
            self.assertFalse(listed["ready"])
            self.assertEqual(listed.get("schema"), "dup.blackbox.pack_list/1")
            self.assertGreaterEqual(int(listed.get("count") or 0), 3)
            self.assertTrue(any(f.get("name") == "events.jsonl" for f in (listed.get("files") or [])))
            list_html = base / "sess.bbpack.zip.pack-list.html"
            list_written = write_pack_list(zpath, list_html, fmt="html")
            self.assertTrue(list_html.is_file())
            list_text = list_html.read_text(encoding="utf-8")
            self.assertIn("ready=false", list_text)
            self.assertIn("no digest check", list_text)
            self.assertEqual(list_written.get("format"), "html")
            self.assertEqual(
                cli_main(["--json", "pack-list", "--pack", str(zpath), "--html"]),
                0,
            )
            self.assertIn("blackbox_pack_list", {t["name"] for t in _stub_tools()})
            mcp_list = _handle_stub(
                Recorder(j), "blackbox_pack_list", {"pack": str(zpath), "html": True}
            )
            self.assertTrue(mcp_list.get("ok"))
            self.assertFalse(mcp_list.get("ready"))
            self.assertTrue(Path(mcp_list["written"]).is_file())

            imported = unpack_session(zpath, base / "out")
            v = verify_session(imported)
            self.assertTrue(v["ok"])
            self.assertFalse(v["ready"])
            self.assertEqual(imported.read_meta().get("status"), "unpacked")
            self.assertTrue((imported.root / "manifest.json").is_file())

    def test_pack_verify_detects_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            j = SessionJournal.create(base, label="tamper")
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            zpath = base / "t.bbpack.zip"
            pack_session(j, zpath)
            with zipfile.ZipFile(zpath, "r") as zin:
                members = {n: zin.read(n) for n in zin.namelist() if n != "events.jsonl"}
            bad = base / "t-bad.bbpack.zip"
            with zipfile.ZipFile(bad, "w") as zout:
                for n, data in members.items():
                    zout.writestr(n, data)
                zout.writestr("events.jsonl", b"TAMPERED\n")
            out = verify_pack(bad)
            self.assertFalse(out["ok"])
            self.assertTrue(out["mismatches"] or out["missing"])
            self.assertFalse(out["ready"])

    def test_cli_mcp_pack_verify(self) -> None:
        self.assertIn("blackbox_pack_verify", [t["name"] for t in _stub_tools()])
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="cli-pv")
            j.append("session.close", {"reason": "t"})
            seal_session(j)
            zpath = Path(tmp) / "p.bbpack.zip"
            pack_session(j, zpath)
            self.assertEqual(cli_main(["--json", "pack-verify", "--pack", str(zpath)]), 0)
            self.assertEqual(cli_main(["--json", "pack-verify", "--pack", str(zpath), "--html"]), 0)
            mcp = _handle_stub(Recorder(j), "blackbox_pack_verify", {"pack": str(zpath)})
            self.assertTrue(mcp.get("ok"))
            self.assertFalse(mcp.get("ready"))
            mcp_html = _handle_stub(
                Recorder(j), "blackbox_pack_verify", {"pack": str(zpath), "html": True}
            )
            self.assertTrue(mcp_html.get("ok"))
            self.assertFalse(mcp_html.get("ready"))
            self.assertTrue(Path(mcp_html["written"]).is_file())
            self.assertIn("blackbox_unpack", [t["name"] for t in _stub_tools()])
            unpacked = _handle_stub(
                Recorder(j),
                "blackbox_unpack",
                {"pack": str(zpath), "dest": str(Path(tmp) / "out")},
            )
            self.assertTrue(unpacked.get("ok"))
            self.assertFalse(unpacked.get("ready"))
            self.assertEqual(unpacked.get("status"), "unpacked")
            self.assertTrue(Path(unpacked["session"]).is_dir())
            refuse = _handle_stub(Recorder(j), "blackbox_unpack", {})
            self.assertFalse(refuse.get("ok"))

    def test_pack_refuses_unsealed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            j = SessionJournal.create(Path(tmp), label="noseal")
            with self.assertRaises(BlackBoxError):
                pack_session(j, Path(tmp) / "x.zip")

    def test_prune_dry_run_and_confirm(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            j = SessionJournal.create(root, label="old")
            j.append("session.close", {"reason": "t"})
            meta = j.read_meta()
            meta["status"] = "closed"
            meta["created_utc"] = "2020-01-01T00:00:00Z"
            j.write_meta(meta)

            plan = plan_prune(root, older_than_days=1.0, include_sealed=False)
            self.assertEqual(len(plan["candidates"]), 1)
            self.assertFalse(plan["ready"])
            self.assertEqual(plan.get("schema"), "dup.blackbox.prune/1")
            html_path = root / "prune.html"
            written = write_prune_plan(root, html_path, fmt="html", older_than_days=1.0)
            self.assertTrue(html_path.is_file())
            text = html_path.read_text(encoding="utf-8")
            self.assertIn("ready=false", text)
            self.assertIn("never PASS", text)
            self.assertEqual(written.get("format"), "html")
            self.assertEqual(
                cli_main(["--json", "prune", "--dir", str(root), "--older-than-days", "1", "--html"]),
                0,
            )
            self.assertEqual(
                cli_main(
                    [
                        "--json",
                        "prune",
                        "--dir",
                        str(root),
                        "--older-than-days",
                        "1",
                        "--html",
                        "--confirm",
                    ]
                ),
                1,
            )
            with self.assertRaises(BlackBoxError):
                apply_prune(plan, confirm=False)
            self.assertIn("blackbox_prune", [t["name"] for t in _stub_tools()])
            rec = Recorder(j)
            mcp_plan = _handle_stub(
                rec, "blackbox_prune", {"older_than_days": 1.0, "html": True}
            )
            self.assertTrue(mcp_plan.get("ok"))
            self.assertFalse(mcp_plan.get("ready"))
            self.assertEqual(mcp_plan.get("format"), "html")
            self.assertTrue(Path(mcp_plan["written"]).is_file())
            mcp_refuse = _handle_stub(rec, "blackbox_prune", {"confirm": True})
            self.assertFalse(mcp_refuse.get("ok"))
            self.assertIn("dry-run", str(mcp_refuse.get("error") or "").lower())
            applied = apply_prune(plan, confirm=True)
            self.assertTrue(applied["ok"])
            self.assertEqual(len(applied["deleted"]), 1)
            self.assertFalse(Path(applied["deleted"][0]).exists())


if __name__ == "__main__":
    unittest.main()
