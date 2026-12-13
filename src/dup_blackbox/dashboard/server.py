"""Loopback-only console for BlackBox sessions."""

from __future__ import annotations

import json
import mimetypes
import secrets
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dup_blackbox import __version__
from dup_blackbox.cassette import export_cassette, import_cassette
from dup_blackbox.claims import (
    assert_claim,
    evaluate_readiness,
    list_claims,
    write_claims,
    write_readiness,
)
from dup_blackbox.exports_index import write_session_exports_index
from dup_blackbox.kinds import build_kinds, write_kinds
from dup_blackbox.dupes import build_dupes, write_dupes
from dup_blackbox.failures import build_failures, write_failures
from dup_blackbox.find import FindError, build_find, write_find
from dup_blackbox.invoked import build_invoked, write_invoked
from dup_blackbox.latency import build_latency, write_latency
from dup_blackbox.pairs import build_pairs, write_pairs
from dup_blackbox.recent import build_recent, write_recent
from dup_blackbox.search import SearchError, build_search, write_search
from dup_blackbox.span import build_span, write_span
from dup_blackbox.summary import build_summary, write_summary
from dup_blackbox.tags import build_tags, write_tags
from dup_blackbox.doctor import run_doctor, run_health, write_doctor, write_health
from dup_blackbox.errors import BlackBoxError, ClaimError, SessionError
from dup_blackbox.gaps import list_gaps, write_gaps
from dup_blackbox.notes import NoteError, append_note, list_notes, write_notes
from dup_blackbox.holes import build_hole_map, write_holes
from dup_blackbox.index import (
    default_index_path,
    query_index,
    rebuild_index,
    write_index_report,
    write_query,
)
from dup_blackbox.journal import SessionJournal
from dup_blackbox.manifest import build_manifest, write_manifest
from dup_blackbox.honesty_lint import lint_paths, write_lint_report
from dup_blackbox.pack import (
    list_pack,
    pack_session,
    unpack_session,
    verify_pack,
    write_pack_list,
    write_pack_verify,
)
from dup_blackbox.policy import resolve_runtime_policy, write_policy_report
from dup_blackbox.proofpack_bridge import (
    ProofPackBridgeError,
    seal_session_with_proofpack,
    write_proofpack_report,
)
from dup_blackbox.record import append_event, record_tool
from dup_blackbox.redact import preview_redact, write_redact_report
from dup_blackbox.prune import plan_prune, write_prune_plan
from dup_blackbox.replay_diff import write_diff
from dup_blackbox.report import write_report
from dup_blackbox.seal import seal_session, verify_session, write_verify
from dup_blackbox.sessions import delete_session, list_sessions, write_sessions
from dup_blackbox.timeline import write_timeline
from dup_blackbox.tools_catalog import write_tools_catalog
from dup_blackbox.watch import write_watch_snapshot

STATIC = Path(__file__).resolve().parent / "static"
_TOKEN = secrets.token_urlsafe(24)


def blackbox_home() -> Path:
    return Path.home() / ".dup-blackbox"


def scratch_map(*, sessions_root: Path) -> dict:
    """Where session journals live. Not PASS. Never wipes DUP_Projects."""
    root = sessions_root.resolve()
    home = blackbox_home()
    return {
        "ok": True,
        "ready": False,
        "sessions_root": str(root),
        "sessions_root_exists": root.is_dir(),
        "blackbox_home": str(home),
        "note": "Scratch map — journals under ~/.dup-blackbox. Not DUP_Projects. Not PASS.",
    }


def browse_folder(initial: str = "") -> dict:
    """Native folder dialog so the console can show a real filesystem path."""
    start = (initial or "").strip().replace("'", "")
    start_line = ""
    if start and Path(start).is_dir():
        start_line = f"$d.SelectedPath = '{start}'; "
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$owner = New-Object System.Windows.Forms.Form; "
        "$owner.TopMost = $true; "
        "$owner.ShowInTaskbar = $false; "
        "$owner.WindowState = 'Minimized'; "
        "$owner.Show(); "
        "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
        "$d.Description = 'BlackBox — sessions folder'; "
        "$d.ShowNewFolderButton = $false; "
        + start_line
        + "$r = $d.ShowDialog($owner); "
        "$owner.Dispose(); "
        "if ($r -eq [System.Windows.Forms.DialogResult]::OK) "
        "{ [Console]::Out.Write($d.SelectedPath) }"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", script],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc), "ready": False}
    chosen = (proc.stdout or "").strip()
    if not chosen:
        return {"ok": False, "cancelled": True, "error": "cancelled", "ready": False}
    path = Path(chosen).expanduser()
    try:
        path = path.resolve()
    except OSError as exc:
        return {"ok": False, "error": str(exc), "ready": False}
    if not path.is_dir():
        return {"ok": False, "error": f"not a directory: {path}", "ready": False}
    return {
        "ok": True,
        "path": str(path),
        "ready": False,
        "note": "Folder chosen — not PASS.",
    }


def loopback_host_header(value: str) -> bool:
    raw = (value or "").strip().lower()
    if not raw or raw.startswith("["):
        return False
    host = raw.split(":")[0] if raw.count(":") == 1 else raw
    return host in {"127.0.0.1", "localhost", "::1"}


class Handler(BaseHTTPRequestHandler):
    sessions_root: Path = Path.home() / ".dup-blackbox" / "sessions"
    token: str = _TOKEN

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        return

    def _json(self, code: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path) -> None:
        if not path.is_file():
            self.send_error(404)
            return
        data = path.read_bytes()
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        # Console HTML/CSS/JS must not stick in browser cache during UX iteration.
        if path.suffix.lower() in {".html", ".css", ".js"}:
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Pragma", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _guard(self) -> bool:
        if not loopback_host_header(self.headers.get("Host") or ""):
            self._json(403, {"ok": False, "error": "localhost only", "ready": False})
            return False
        return True

    def do_GET(self) -> None:  # noqa: N802
        if not self._guard():
            return
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            html = (STATIC / "index.html").read_text(encoding="utf-8")
            html = html.replace("__BLACKBOX_TOKEN__", self.token)
            html = html.replace("__BLACKBOX_VERSION__", __version__)
            data = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/api/health":
            self._json(200, run_health(sessions_root=self.sessions_root))
            return
        if path == "/api/scratch":
            self._json(200, scratch_map(sessions_root=self.sessions_root))
            return
        if path == "/api/sessions":
            qs = parse_qs(parsed.query)
            deep = (qs.get("deep") or ["0"])[0] in ("1", "true", "yes")
            status = (qs.get("status") or [""])[0]
            try:
                limit = int((qs.get("limit") or ["0"])[0] or 0)
            except ValueError:
                limit = 0
            self._json(
                200,
                list_sessions(self.sessions_root, status=status, limit=limit, deep=deep),
            )
            return
        if path == "/api/session":
            qs = parse_qs(parsed.query)
            sp = (qs.get("path") or [""])[0]
            if not sp:
                self._json(400, {"ok": False, "error": "path required"})
                return
            try:
                journal = SessionJournal.open(Path(sp))
                holes = build_hole_map(journal)
                events = [e.to_dict() for e in journal.iter_events()]
                readiness = evaluate_readiness(journal)
                self._json(
                    200,
                    {
                        "ok": True,
                        "meta": journal.read_meta(),
                        "events": events,
                        "holes": holes,
                        "readiness": readiness,
                        "ready": False,
                    },
                )
            except Exception as exc:  # noqa: BLE001
                self._json(400, {"ok": False, "error": str(exc), "ready": False})
            return
        self.send_error(404)

    def do_POST(self) -> None:  # noqa: N802
        if not self._guard():
            return
        token = self.headers.get("X-BlackBox-Token") or ""
        if token != self.token:
            self._json(403, {"ok": False, "error": "bad token", "ready": False})
            return
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._json(400, {"ok": False, "error": "invalid JSON", "ready": False})
            return
        try:
            if parsed.path == "/api/browse":
                chosen = browse_folder(str(body.get("path") or self.sessions_root))
                if chosen.get("ok"):
                    Handler.sessions_root = Path(str(chosen["path"]))
                    Handler.sessions_root.mkdir(parents=True, exist_ok=True)
                    health = run_health(sessions_root=Handler.sessions_root)
                    chosen["health"] = health
                    chosen["scratch"] = scratch_map(sessions_root=Handler.sessions_root)
                self._json(200, chosen)
                return
            if parsed.path == "/api/index":
                data = rebuild_index(self.sessions_root)
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = self.sessions_root / (
                        "index.html" if fmt == "html" else "index.json"
                    )
                    self._json(200, write_index_report(data, dest, fmt=fmt))
                    return
                self._json(200, data)
                return
            if parsed.path == "/api/sessions":
                deep = bool(body.get("deep", True))
                status = str(body.get("status") or "")
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = self.sessions_root / ("sessions.html" if fmt == "html" else "sessions.json")
                    self._json(
                        200,
                        write_sessions(
                            self.sessions_root,
                            dest,
                            fmt=fmt,
                            status=status,
                            limit=limit,
                            deep=deep,
                        ),
                    )
                    return
                self._json(
                    200,
                    list_sessions(self.sessions_root, status=status, limit=limit, deep=deep),
                )
                return
            if parsed.path == "/api/doctor":
                deep = bool(body.get("deep", True))
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = self.sessions_root / ("doctor.html" if fmt == "html" else "doctor.json")
                    self._json(200, write_doctor(self.sessions_root, dest, fmt=fmt, deep=deep))
                    return
                self._json(200, run_doctor(sessions_root=self.sessions_root, deep=deep))
                return
            if parsed.path == "/api/health":
                fmt = str(body.get("format") or "html").lower()
                if fmt in ("html", "json"):
                    dest = self.sessions_root / (
                        "health.html" if fmt == "html" else "health.json"
                    )
                    self._json(200, write_health(self.sessions_root, dest, fmt=fmt))
                    return
                self._json(200, run_health(sessions_root=self.sessions_root))
                return
            if parsed.path == "/api/init":
                label = str(body.get("label") or "console").strip() or "console"
                agent = str(body.get("agent") or "console").strip() or "console"
                journal = SessionJournal.create(self.sessions_root, label=label, agent=agent)
                meta = journal.read_meta()
                self._json(
                    200,
                    {
                        "ok": True,
                        "ready": False,
                        "session": str(journal.root),
                        "session_id": meta.get("session_id"),
                        "status": meta.get("status"),
                        "honesty": (
                            "New recording session created from console. "
                            "Init ≠ PASS / ≠ soak / ≠ authentic."
                        ),
                    },
                )
                return
            if parsed.path == "/api/policy":
                profile = str(body.get("profile") or "default").strip() or "default"
                try:
                    limiter, deny, spec = resolve_runtime_policy(profile=profile)
                except (OSError, ValueError) as exc:
                    self._json(400, {"ok": False, "error": str(exc), "ready": False})
                    return
                data = {
                    "ok": True,
                    "ready": False,
                    **spec.to_public(),
                    "limiter": None
                    if limiter is None
                    else {"max_calls": limiter.max_calls, "window_sec": limiter.window_sec},
                    "deny_patterns": list(deny.patterns),
                    "honesty": (
                        "Resolved soft MCP policy — policy.refuse, never hard ban / never PASS."
                    ),
                }
                fmt = str(body.get("format") or "html").lower()
                if fmt in ("html", "json"):
                    dest = self.sessions_root / ("policy.html" if fmt == "html" else "policy.json")
                    self._json(200, write_policy_report(data, dest, fmt=fmt))
                    return
                self._json(200, data)
                return
            if parsed.path == "/api/lint":
                raw_paths = body.get("paths")
                if isinstance(raw_paths, list) and raw_paths:
                    path_list = [Path(str(p)) for p in raw_paths]
                else:
                    path_list = [self.sessions_root]
                data = lint_paths(path_list)
                fmt = str(body.get("format") or "html").lower()
                if fmt in ("html", "json"):
                    dest = self.sessions_root / ("lint.html" if fmt == "html" else "lint.json")
                    self._json(200, write_lint_report(data, dest, fmt=fmt))
                    return
                self._json(200, data)
                return
            if parsed.path == "/api/tools":
                fmt = str(body.get("format") or "html").lower()
                if fmt not in ("html", "json"):
                    fmt = "html"
                dest = self.sessions_root / ("tools.html" if fmt == "html" else "tools.json")
                self._json(200, write_tools_catalog(dest, fmt=fmt))
                return
            if parsed.path == "/api/redact":
                if "payload" in body and body.get("payload") is not None:
                    value = body.get("payload")
                else:
                    text = str(body.get("text") or "").strip()
                    if not text:
                        self._json(
                            400,
                            {
                                "ok": False,
                                "error": "refuse: redact requires payload or text",
                                "ready": False,
                            },
                        )
                        return
                    try:
                        value = json.loads(text)
                    except json.JSONDecodeError as exc:
                        self._json(
                            400,
                            {
                                "ok": False,
                                "error": f"refuse: invalid JSON text: {exc}",
                                "ready": False,
                            },
                        )
                        return
                data = preview_redact(value)
                fmt = str(body.get("format") or "html").lower()
                if fmt in ("html", "json"):
                    dest = self.sessions_root / (
                        "redact.html" if fmt == "html" else "redact.json"
                    )
                    self._json(200, write_redact_report(data, dest, fmt=fmt))
                    return
                self._json(200, data)
                return
            if parsed.path == "/api/pack-verify":
                pack = str(body.get("pack") or "").strip()
                if not pack:
                    self._json(400, {"ok": False, "error": "pack path required", "ready": False})
                    return
                fmt = str(body.get("format") or "html").lower()
                zpath = Path(pack)
                try:
                    if fmt in ("html", "json"):
                        dest = zpath.parent / (
                            zpath.name + (".pack-verify.html" if fmt == "html" else ".pack-verify.json")
                        )
                        self._json(200, write_pack_verify(zpath, dest, fmt=fmt))
                        return
                    self._json(200, verify_pack(zpath))
                except BlackBoxError as exc:
                    self._json(400, {"ok": False, "error": str(exc), "ready": False})
                return
            if parsed.path == "/api/pack-list":
                pack = str(body.get("pack") or "").strip()
                if not pack:
                    self._json(400, {"ok": False, "error": "pack path required", "ready": False})
                    return
                fmt = str(body.get("format") or "html").lower()
                zpath = Path(pack)
                try:
                    if fmt in ("html", "json"):
                        dest = zpath.parent / (
                            zpath.name + (".pack-list.html" if fmt == "html" else ".pack-list.json")
                        )
                        self._json(200, write_pack_list(zpath, dest, fmt=fmt))
                        return
                    self._json(200, list_pack(zpath))
                except BlackBoxError as exc:
                    self._json(400, {"ok": False, "error": str(exc), "ready": False})
                return
            if parsed.path == "/api/unpack":
                pack = str(body.get("pack") or "").strip()
                if not pack:
                    self._json(400, {"ok": False, "error": "pack path required", "ready": False})
                    return
                dest_raw = str(body.get("dest") or "").strip()
                dest_root = Path(dest_raw) if dest_raw else self.sessions_root
                try:
                    journal = unpack_session(Path(pack), dest_root)
                except (BlackBoxError, SessionError) as exc:
                    self._json(400, {"ok": False, "error": str(exc), "ready": False})
                    return
                meta = journal.read_meta()
                self._json(
                    200,
                    {
                        "ok": True,
                        "ready": False,
                        "session": str(journal.root),
                        "session_id": meta.get("session_id"),
                        "status": meta.get("status"),
                        "honesty": meta.get("honesty")
                        or "Unpacked pack — inspection only, not live replay / not PASS.",
                    },
                )
                return
            if parsed.path == "/api/cassette-import":
                cass = str(body.get("cassette") or "").strip()
                if not cass:
                    self._json(400, {"ok": False, "error": "cassette path required", "ready": False})
                    return
                dest_raw = str(body.get("dest") or "").strip()
                dest_root = Path(dest_raw) if dest_raw else self.sessions_root
                try:
                    journal = import_cassette(Path(cass), dest_root)
                except (BlackBoxError, SessionError) as exc:
                    self._json(400, {"ok": False, "error": str(exc), "ready": False})
                    return
                meta = journal.read_meta()
                self._json(
                    200,
                    {
                        "ok": True,
                        "ready": False,
                        "session": str(journal.root),
                        "session_id": meta.get("session_id"),
                        "status": meta.get("status"),
                        "honesty": meta.get("honesty")
                        or "Imported for inspection — not live MCP replay / not PASS.",
                    },
                )
                return
            if parsed.path == "/api/session-delete":
                sp = str(body.get("path") or "").strip()
                if not sp:
                    self._json(400, {"ok": False, "error": "path required", "ready": False})
                    return
                if not bool(body.get("confirm")):
                    self._json(
                        400,
                        {
                            "ok": False,
                            "error": "refuse: session delete requires confirm=true",
                            "ready": False,
                        },
                    )
                    return
                try:
                    self._json(
                        200,
                        delete_session(
                            Path(sp),
                            self.sessions_root,
                            confirm=True,
                        ),
                    )
                except (BlackBoxError, SessionError) as exc:
                    self._json(400, {"ok": False, "error": str(exc), "ready": False})
                return
            if parsed.path == "/api/prune":
                if bool(body.get("confirm")):
                    self._json(
                        400,
                        {
                            "ok": False,
                            "error": "refuse: console prune is dry-run plan only — drop confirm",
                            "ready": False,
                        },
                    )
                    return
                try:
                    older = float(
                        body.get("older_than_days")
                        if body.get("older_than_days") is not None
                        else 30.0
                    )
                except (TypeError, ValueError):
                    self._json(400, {"ok": False, "error": "older_than_days must be number", "ready": False})
                    return
                include_sealed = bool(body.get("include_sealed"))
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = self.sessions_root / ("prune.html" if fmt == "html" else "prune.json")
                    self._json(
                        200,
                        write_prune_plan(
                            self.sessions_root,
                            dest,
                            fmt=fmt,
                            older_than_days=older,
                            include_sealed=include_sealed,
                        ),
                    )
                    return
                plan = plan_prune(
                    self.sessions_root,
                    older_than_days=older,
                    include_sealed=include_sealed,
                )
                plan["dry_run"] = True
                self._json(200, plan)
                return
            if parsed.path == "/api/query":
                db = default_index_path(self.sessions_root)
                kind = str(body.get("kind") or "")
                tool = str(body.get("tool") or "")
                call_id = str(body.get("call_id") or "")
                session_id = str(body.get("session_id") or "")
                try:
                    limit = int(body.get("limit") or 100)
                except (TypeError, ValueError):
                    limit = 100
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = self.sessions_root / ("query.html" if fmt == "html" else "query.json")
                    self._json(
                        200,
                        write_query(
                            db,
                            dest,
                            fmt=fmt,
                            kind=kind,
                            tool=tool,
                            call_id=call_id,
                            session_id=session_id,
                            limit=limit,
                        ),
                    )
                    return
                self._json(
                    200,
                    query_index(
                        db,
                        kind=kind,
                        tool=tool,
                        call_id=call_id,
                        session_id=session_id,
                        limit=limit,
                    ),
                )
                return

            sp = str(body.get("path") or "")
            if not sp:
                self._json(400, {"ok": False, "error": "path required", "ready": False})
                return
            journal = SessionJournal.open(Path(sp))
            if parsed.path == "/api/seal":
                seal = seal_session(
                    journal, skip_proofpack=bool(body.get("skip_proofpack"))
                )
                data = {
                    "ok": True,
                    "seal": seal,
                    "ready": False,
                    "status": "sealed",
                    "seal_sha256": seal.get("seal_sha256"),
                    "manifest": seal.get("manifest"),
                    "exports": seal.get("exports"),
                    "proofpack": seal.get("proofpack"),
                    "honesty": "seal — seal ≠ PASS / ≠ authentic.",
                }
                if bool(body.get("pack")):
                    dest = journal.root.parent / f"{journal.root.name}.bbpack.zip"
                    data["pack"] = pack_session(journal, dest)
                self._json(200, data)
                return
            if parsed.path == "/api/verify":
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("verify.html" if fmt == "html" else "verify.json")
                    result = write_verify(journal, dest, fmt=fmt)
                    self._json(200 if result.get("ok") else 422, result)
                    return
                result = verify_session(journal)
                self._json(200 if result.get("ok") else 422, result)
                return
            if parsed.path == "/api/close":
                want_seal = bool(body.get("seal"))
                want_pack = bool(body.get("pack"))
                if want_pack and not want_seal:
                    self._json(
                        400,
                        {
                            "ok": False,
                            "error": "refuse: pack requires seal (pack needs a sealed session)",
                            "ready": False,
                        },
                    )
                    return
                reason = str(body.get("reason") or "console").strip() or "console"
                ev = journal.append("session.close", {"reason": reason})
                data: dict = {
                    "ok": True,
                    "seq": ev.seq,
                    "ready": False,
                    "status": "closed",
                    "honesty": "session.close — not PASS / not soak / not authentic.",
                }
                if not want_seal:
                    meta = journal.read_meta()
                    if meta.get("status") != "sealed":
                        meta["status"] = "closed"
                        journal.write_meta(meta)
                    data["status"] = meta.get("status")
                    self._json(200, data)
                    return
                seal = seal_session(
                    journal, skip_proofpack=bool(body.get("skip_proofpack"))
                )
                data.update(
                    {
                        "status": "sealed",
                        "seal": seal,
                        "seal_sha256": seal.get("seal_sha256"),
                        "manifest": seal.get("manifest"),
                        "exports": seal.get("exports"),
                        "proofpack": seal.get("proofpack"),
                        "honesty": "session.close + seal — seal ≠ PASS / ≠ authentic.",
                    }
                )
                if want_pack:
                    dest = journal.root.parent / f"{journal.root.name}.bbpack.zip"
                    data["pack"] = pack_session(journal, dest)
                self._json(200, data)
                return
            if parsed.path == "/api/claims":
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("claims.html" if fmt == "html" else "claims.json")
                    self._json(200, write_claims(journal, dest, fmt=fmt, limit=limit))
                    return
                self._json(200, list_claims(journal, limit=limit))
                return
            if parsed.path == "/api/summary":
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("summary.html" if fmt == "html" else "summary.json")
                    self._json(200, write_summary(journal, dest, fmt=fmt))
                    return
                self._json(200, build_summary(journal))
                return
            if parsed.path == "/api/kinds":
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("kinds.html" if fmt == "html" else "kinds.json")
                    self._json(200, write_kinds(journal, dest, fmt=fmt, limit=limit))
                    return
                self._json(200, build_kinds(journal, limit=limit))
                return
            if parsed.path == "/api/recent":
                try:
                    limit = int(body.get("limit") or 20)
                except (TypeError, ValueError):
                    limit = 20
                kind = str(body.get("kind") or "")
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("recent.html" if fmt == "html" else "recent.json")
                    self._json(
                        200, write_recent(journal, dest, fmt=fmt, limit=limit, kind=kind)
                    )
                    return
                self._json(200, build_recent(journal, limit=limit, kind=kind))
                return
            if parsed.path == "/api/pairs":
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("pairs.html" if fmt == "html" else "pairs.json")
                    self._json(200, write_pairs(journal, dest, fmt=fmt))
                    return
                self._json(200, build_pairs(journal))
                return
            if parsed.path == "/api/failures":
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / (
                        "failures.html" if fmt == "html" else "failures.json"
                    )
                    self._json(200, write_failures(journal, dest, fmt=fmt, limit=limit))
                    return
                self._json(200, build_failures(journal, limit=limit))
                return
            if parsed.path == "/api/invoked":
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / (
                        "invoked.html" if fmt == "html" else "invoked.json"
                    )
                    self._json(200, write_invoked(journal, dest, fmt=fmt, limit=limit))
                    return
                self._json(200, build_invoked(journal, limit=limit))
                return
            if parsed.path == "/api/tags":
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("tags.html" if fmt == "html" else "tags.json")
                    self._json(200, write_tags(journal, dest, fmt=fmt, limit=limit))
                    return
                self._json(200, build_tags(journal, limit=limit))
                return
            if parsed.path == "/api/span":
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("span.html" if fmt == "html" else "span.json")
                    self._json(200, write_span(journal, dest, fmt=fmt))
                    return
                self._json(200, build_span(journal))
                return
            if parsed.path == "/api/find":
                call_id = str(body.get("call_id") or "")
                fmt = str(body.get("format") or "").lower()
                try:
                    if fmt in ("html", "json"):
                        dest = journal.root / (
                            "find.html" if fmt == "html" else "find.json"
                        )
                        self._json(200, write_find(journal, dest, call_id, fmt=fmt))
                        return
                    self._json(200, build_find(journal, call_id))
                except FindError as exc:
                    self._json(422, {"ok": False, "error": str(exc), "ready": False})
                return
            if parsed.path == "/api/dupes":
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("dupes.html" if fmt == "html" else "dupes.json")
                    self._json(200, write_dupes(journal, dest, fmt=fmt, limit=limit))
                    return
                self._json(200, build_dupes(journal, limit=limit))
                return
            if parsed.path == "/api/latency":
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / (
                        "latency.html" if fmt == "html" else "latency.json"
                    )
                    self._json(200, write_latency(journal, dest, fmt=fmt, limit=limit))
                    return
                self._json(200, build_latency(journal, limit=limit))
                return
            if parsed.path == "/api/search":
                query = str(body.get("query") or "")
                kind = str(body.get("kind") or "")
                try:
                    limit = int(body.get("limit") or 50)
                except (TypeError, ValueError):
                    limit = 50
                case_sensitive = bool(body.get("case_sensitive"))
                fmt = str(body.get("format") or "").lower()
                try:
                    if fmt in ("html", "json"):
                        dest = journal.root / (
                            "search.html" if fmt == "html" else "search.json"
                        )
                        self._json(
                            200,
                            write_search(
                                journal,
                                dest,
                                query,
                                fmt=fmt,
                                kind=kind,
                                limit=limit,
                                case_sensitive=case_sensitive,
                            ),
                        )
                        return
                    self._json(
                        200,
                        build_search(
                            journal,
                            query,
                            kind=kind,
                            limit=limit,
                            case_sensitive=case_sensitive,
                        ),
                    )
                except SearchError as exc:
                    self._json(422, {"ok": False, "error": str(exc), "ready": False})
                return
            if parsed.path == "/api/exports":
                fmt = str(body.get("format") or "html").lower()
                if fmt not in ("html", "json"):
                    fmt = "html"
                dest = journal.root / (
                    "exports_index.html" if fmt == "html" else "exports_index.json"
                )
                self._json(200, write_session_exports_index(journal, dest, fmt=fmt))
                return
            if parsed.path == "/api/claim":
                text = str(body.get("text") or "")
                try:
                    result = assert_claim(journal, text)
                except ClaimError as exc:
                    self._json(422, {"ok": False, "error": str(exc), "ready": False})
                    return
                self._json(200, result)
                return
            if parsed.path == "/api/note":
                try:
                    result = append_note(
                        journal,
                        str(body.get("text") or ""),
                        tag=str(body.get("tag") or ""),
                    )
                except NoteError as exc:
                    self._json(422, {"ok": False, "error": str(exc), "ready": False})
                    return
                self._json(200, result)
                return
            if parsed.path == "/api/notes":
                tag = str(body.get("tag") or "")
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("notes.html" if fmt == "html" else "notes.json")
                    self._json(200, write_notes(journal, dest, fmt=fmt, tag=tag, limit=limit))
                    return
                self._json(200, list_notes(journal, tag=tag, limit=limit))
                return
            if parsed.path == "/api/gaps":
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / ("gaps.html" if fmt == "html" else "gaps.json")
                    self._json(200, write_gaps(journal, dest, fmt=fmt, limit=limit))
                    return
                self._json(200, list_gaps(journal, limit=limit))
                return
            if parsed.path == "/api/event":
                kind = str(body.get("kind") or "")
                payload = body.get("payload")
                if payload is None:
                    payload = {}
                if isinstance(payload, str):
                    try:
                        payload = json.loads(payload or "{}")
                    except json.JSONDecodeError as exc:
                        self._json(
                            400,
                            {"ok": False, "error": f"refuse: invalid payload JSON: {exc}", "ready": False},
                        )
                        return
                if not isinstance(payload, dict):
                    self._json(400, {"ok": False, "error": "refuse: payload must be object", "ready": False})
                    return
                try:
                    self._json(
                        200,
                        append_event(
                            journal,
                            kind,
                            payload=payload,
                            digest_of=body.get("digest_of"),
                        ),
                    )
                except BlackBoxError as exc:
                    self._json(400, {"ok": False, "error": str(exc), "ready": False})
                return
            if parsed.path == "/api/tool":
                try:
                    self._json(
                        200,
                        record_tool(
                            journal,
                            phase=str(body.get("phase") or ""),
                            name=str(body.get("name") or ""),
                            call_id=str(body.get("call_id") or ""),
                            arguments=body.get("arguments"),
                            result=body.get("result"),
                            is_error=bool(body.get("is_error")),
                        ),
                    )
                except BlackBoxError as exc:
                    self._json(400, {"ok": False, "error": str(exc), "ready": False})
                return
            if parsed.path == "/api/gap":
                reason = str(body.get("reason") or "").strip()
                if not reason:
                    raise BlackBoxError("refuse: capture.gap requires reason")
                ev = journal.append(
                    "capture.gap",
                    {
                        "reason": reason,
                        "note": str(body.get("note") or ""),
                        "ready": False,
                        "honesty": "capture.gap marks unobserved interval — never PASS.",
                    },
                )
                self._json(
                    200,
                    {
                        "ok": True,
                        "seq": ev.seq,
                        "event_hash": ev.event_hash,
                        "ready": False,
                        "honesty": "capture.gap recorded — continuity contradicted.",
                    },
                )
                return
            if parsed.path == "/api/cassette":
                fmt = str(body.get("format") or "json").lower()
                if fmt == "html":
                    dest = journal.root / "cassette.html"
                    self._json(200, export_cassette(journal, dest, fmt="html"))
                    return
                dest = journal.root / "cassette.json"
                self._json(200, export_cassette(journal, dest, fmt="json"))
                return
            if parsed.path == "/api/readiness":
                fmt = str(body.get("format") or "").lower()
                if fmt == "html":
                    dest = journal.root / "readiness.html"
                    self._json(200, write_readiness(journal, dest, fmt="html"))
                    return
                if fmt == "json":
                    dest = journal.root / "readiness.json"
                    self._json(200, write_readiness(journal, dest, fmt="json"))
                    return
                self._json(200, evaluate_readiness(journal))
                return
            if parsed.path == "/api/report":
                fmt = str(body.get("format") or "json").lower()
                if fmt == "html":
                    dest = journal.root / "report.html"
                    self._json(200, write_report(journal, dest, fmt="html"))
                    return
                dest = journal.root / "report.json"
                self._json(200, write_report(journal, dest, fmt="json"))
                return
            if parsed.path == "/api/timeline":
                fmt = str(body.get("format") or "html").lower()
                kind = str(body.get("kind") or "")
                try:
                    limit = int(body.get("limit") or 0)
                except (TypeError, ValueError):
                    limit = 0
                try:
                    since_seq = int(body.get("since_seq") or 0)
                except (TypeError, ValueError):
                    since_seq = 0
                if fmt == "json":
                    dest = journal.root / "timeline.json"
                    self._json(
                        200,
                        write_timeline(
                            journal,
                            dest,
                            fmt="json",
                            kind=kind,
                            limit=limit,
                            since_seq=since_seq,
                        ),
                    )
                    return
                dest = journal.root / "timeline.html"
                self._json(
                    200,
                    write_timeline(
                        journal,
                        dest,
                        fmt="html",
                        kind=kind,
                        limit=limit,
                        since_seq=since_seq,
                    ),
                )
                return
            if parsed.path == "/api/holes":
                fmt = str(body.get("format") or "html").lower()
                if fmt == "json":
                    dest = journal.root / "hole_map.json"
                    self._json(200, write_holes(journal, dest, fmt="json"))
                    return
                dest = journal.root / "hole_map.html"
                self._json(200, write_holes(journal, dest, fmt="html"))
                return
            if parsed.path == "/api/pack":
                dest = journal.root.parent / f"{journal.root.name}.bbpack.zip"
                self._json(200, pack_session(journal, dest))
                return
            if parsed.path == "/api/diff":
                other = str(body.get("other") or body.get("other_session") or "").strip()
                if not other:
                    self._json(400, {"ok": False, "error": "other session path required", "ready": False})
                    return
                try:
                    right = SessionJournal.open(Path(other))
                except Exception as exc:  # noqa: BLE001
                    self._json(400, {"ok": False, "error": str(exc), "ready": False})
                    return
                fmt = str(body.get("format") or "html").lower()
                if fmt not in ("html", "json"):
                    fmt = "html"
                dest = journal.root / ("replay_diff.html" if fmt == "html" else "replay_diff.json")
                self._json(200, write_diff(journal, right, dest, fmt=fmt))
                return
            if parsed.path == "/api/watch":
                kind = str(body.get("kind") or "")
                try:
                    since_seq = int(body.get("since_seq") or 0)
                    max_events = int(body.get("max_events") or 0)
                except (TypeError, ValueError):
                    self._json(
                        400,
                        {"ok": False, "error": "since_seq/max_events must be int", "ready": False},
                    )
                    return
                fmt = str(body.get("format") or "html").lower()
                if fmt not in ("html", "json"):
                    fmt = "html"
                dest = journal.root / ("watch.html" if fmt == "html" else "watch.json")
                self._json(
                    200,
                    write_watch_snapshot(
                        journal,
                        dest,
                        fmt=fmt,
                        kind=kind,
                        since_seq=since_seq,
                        max_events=max_events,
                    ),
                )
                return
            if parsed.path == "/api/proofpack":
                try:
                    note = seal_session_with_proofpack(
                        journal, dry_run=bool(body.get("dry_run"))
                    )
                except ProofPackBridgeError as exc:
                    self._json(400, {"ok": False, "error": str(exc), "ready": False})
                    return
                fmt = str(body.get("format") or "").lower()
                if fmt in ("html", "json"):
                    dest = journal.root / (
                        "proofpack_bridge.html" if fmt == "html" else "proofpack_bridge.json"
                    )
                    self._json(200, write_proofpack_report(note, dest, fmt=fmt))
                    return
                self._json(200, note)
                return
            if parsed.path == "/api/manifest":
                fmt = str(body.get("format") or "").lower()
                if fmt == "html":
                    dest = journal.root / "manifest.html"
                    self._json(200, write_manifest(journal, dest, fmt="html"))
                    return
                if fmt == "json":
                    dest = journal.root / "manifest.json"
                    self._json(200, write_manifest(journal, dest, fmt="json"))
                    return
                self._json(200, build_manifest(journal))
                return
        except Exception as exc:  # noqa: BLE001
            self._json(400, {"ok": False, "error": str(exc), "ready": False})
            return
        self.send_error(404)


def serve(*, host: str = "127.0.0.1", port: int = 8765, sessions_root: Path | None = None) -> int:
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("console binds loopback only (fail-closed)")
    Handler.sessions_root = (sessions_root or (Path.home() / ".dup-blackbox" / "sessions")).resolve()
    Handler.sessions_root.mkdir(parents=True, exist_ok=True)
    Handler.token = secrets.token_urlsafe(24)
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"DUP BlackBox console v{__version__} → http://{host}:{port}/")
    print(f"sessions: {Handler.sessions_root}")
    print("honesty: UI liveness ≠ PASS / ≠ soak")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    return 0
