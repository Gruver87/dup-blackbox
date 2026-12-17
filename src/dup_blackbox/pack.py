"""Pack/unpack sealed session directories as inspection zip artifacts.

Zip != live MCP replay. Zip != PASS / soak / authentic.
"""

from __future__ import annotations

import json
import time
import zipfile
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError, SessionError
from dup_blackbox.journal import EVENTS_NAME, META_NAME, SessionJournal, sha256_hex
from dup_blackbox.seal import SEAL_NAME, verify_session

# Integrity-relevant + optional operator artifacts.
INCLUDE_NAMES = (
    EVENTS_NAME,
    META_NAME,
    SEAL_NAME,
    "hole_map.json",
    "hole_map.html",
    "cassette.json",
    "cassette.html",
    "report.json",
    "report.html",
    "manifest.json",
    "manifest.html",
    "readiness.json",
    "readiness.html",
    "verify.json",
    "verify.html",
    "timeline.json",
    "timeline.html",
    "notes.json",
    "notes.html",
    "gaps.json",
    "gaps.html",
    "claims.json",
    "claims.html",
    "summary.json",
    "summary.html",
    "kinds.json",
    "kinds.html",
    "recent.json",
    "recent.html",
    "pairs.json",
    "pairs.html",
    "failures.json",
    "failures.html",
    "invoked.json",
    "invoked.html",
    "tags.json",
    "tags.html",
    "span.json",
    "span.html",
    "find.json",
    "find.html",
    "dupes.json",
    "dupes.html",
    "latency.json",
    "latency.html",
    "search.json",
    "search.html",
    "exports_index.json",
    "exports_index.html",
    "replay_diff.json",
    "replay_diff.html",
    "watch.json",
    "watch.html",
    "proofpack_bridge.json",
    "proofpack_bridge.html",
)

PACK_SCHEMA = "dup.blackbox.pack/1"
# Extra zip members written by pack (not always present on the live session dir).
UNPACK_EXTRA_NAMES = ("verify_offline.html",)


def pack_session(journal: SessionJournal, dest: Path) -> dict[str, Any]:
    """Zip selected session files after chain+seal verify."""
    chain = journal.verify_chain()
    seal_path = journal.root / SEAL_NAME
    if not seal_path.is_file():
        raise BlackBoxError("refuse: pack requires seal.json — run blackbox seal first")
    verify = verify_session(journal)
    if not verify.get("ok"):
        raise BlackBoxError("refuse: pack requires verify ok=true")

    dest = dest.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise BlackBoxError(f"refuse: pack destination exists: {dest}")

    # Coverage receipt must ride with digests — absent != empty hole map.
    holes_path = journal.root / "hole_map.json"
    if not holes_path.is_file():
        raise BlackBoxError(
            "refuse: pack requires hole_map.json (absent != empty; run blackbox seal first)"
        )

    included: list[dict[str, Any]] = []
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in INCLUDE_NAMES:
            path = journal.root / name
            if not path.is_file():
                continue
            data = path.read_bytes()
            zf.writestr(name, data)
            included.append({"name": name, "bytes": len(data), "sha256": sha256_hex(data)})
        if not any(e["name"] == "hole_map.json" for e in included):
            raise BlackBoxError("refuse: pack omitted hole_map.json")
        # Browser recipient page (Web Crypto SHA-256 only — not full verify / never PASS).
        from dup_blackbox.pack_html import HTML_NAME, recipient_html_bytes_for_pack

        holes_meta = _hole_map_coverage(holes_path.read_bytes())
        draft_manifest = {
            "schema": PACK_SCHEMA,
            "packed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "session_id": journal.read_meta().get("session_id"),
            "tip_hash": chain.get("tip_hash"),
            "seal_sha256": verify.get("seal_sha256"),
            "files": list(included),
            "hole_map": holes_meta,
            "ready": False,
            "honesty": (
                "Pack is a frozen inspection zip of observed session files. "
                "Unpack rebuilds a directory for offline review — not live MCP replay. "
                "hole_map.json is required in-pack (absent != empty coverage). "
                "Not PASS / not soak / not authentic. Sealed != complete."
            ),
        }
        html_bytes = recipient_html_bytes_for_pack(
            draft_manifest,
            pack_label=dest.name,
        )
        zf.writestr(HTML_NAME, html_bytes)
        included.append(
            {"name": HTML_NAME, "bytes": len(html_bytes), "sha256": sha256_hex(html_bytes)}
        )
        manifest = {
            **draft_manifest,
            "files": included,
            "recipient_html": HTML_NAME,
        }
        zf.writestr("pack_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    raw = dest.read_bytes()
    zip_digest = sha256_hex(raw)
    # Sibling HTML includes zip SHA-256 (in-zip copy cannot, zip not closed yet).
    sibling_html: str | None = None
    try:
        from dup_blackbox.pack_html import write_recipient_html

        sibling = dest.with_suffix(dest.suffix + ".verify_offline.html")
        if not sibling.exists():
            write_recipient_html(dest, sibling)
            sibling_html = str(sibling)
    except BlackBoxError:
        sibling_html = None

    return {
        "ok": True,
        "ready": False,
        "path": str(dest),
        "sha256": zip_digest,
        "files": len(included),
        "session_id": manifest["session_id"],
        "recipient_html": HTML_NAME,
        "recipient_html_sibling": sibling_html,
        "honesty": manifest["honesty"],
    }


def unpack_session(zip_path: Path, dest_root: Path) -> SessionJournal:
    """Extract pack zip into a new session directory and verify chain+seal."""
    zip_path = zip_path.resolve()
    if not zip_path.is_file():
        raise BlackBoxError(f"pack zip missing: {zip_path}")
    dest_root = dest_root.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        if EVENTS_NAME not in names or META_NAME not in names:
            raise BlackBoxError("refuse: pack missing events.jsonl or session.json")
        if "pack_manifest.json" in names:
            try:
                man = json.loads(zf.read("pack_manifest.json").decode("utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise BlackBoxError(f"unreadable pack_manifest.json: {exc}") from exc
            if man.get("schema") != PACK_SCHEMA:
                raise BlackBoxError("refuse: unknown pack schema")
            sid = str(man.get("session_id") or zip_path.stem)
        else:
            sid = zip_path.stem
        root = dest_root / (sid + "-unpacked")
        if root.exists():
            raise SessionError(f"unpack target exists: {root}")
        root.mkdir(parents=False)
        for name in (*INCLUDE_NAMES, *UNPACK_EXTRA_NAMES):
            if name not in names:
                continue
            # Zip-slip guard: only basename members we allow.
            if "/" in name or "\\" in name or name.startswith(".."):
                raise BlackBoxError(f"refuse: unsafe zip member {name}")
            (root / name).write_bytes(zf.read(name))

    journal = SessionJournal.open(root)
    meta = journal.read_meta()
    meta["status"] = "unpacked"
    meta["unpacked_from"] = str(zip_path)
    meta["honesty"] = "Unpacked pack — inspection only, not live replay / not PASS."
    journal.write_meta(meta)
    journal.verify_chain()
    if (root / SEAL_NAME).is_file():
        v = verify_session(journal)
        if not v.get("ok"):
            raise BlackBoxError("refuse: unpacked seal verify failed")
    return journal


def _hole_map_coverage(raw: bytes) -> dict[str, Any]:
    """Parse hole_map.json bytes into a coverage receipt (not PASS)."""
    try:
        holes = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {
            "present": True,
            "parse_ok": False,
            "error": str(exc),
            "residual_count": None,
            "empty": False,
        }
    if not isinstance(holes, dict):
        return {
            "present": True,
            "parse_ok": False,
            "error": "hole_map.json root is not an object",
            "residual_count": None,
            "empty": False,
        }
    residual = holes.get("residual_count")
    try:
        residual_n = int(residual) if residual is not None else None
    except (TypeError, ValueError):
        residual_n = None
    return {
        "present": True,
        "parse_ok": True,
        "residual_count": residual_n,
        "empty": residual_n == 0,
        "rail_counts": holes.get("rail_counts"),
        "still_attackable_n": len(holes.get("still_attackable") or [])
        if isinstance(holes.get("still_attackable"), list)
        else None,
    }


def verify_pack(zip_path: Path) -> dict[str, Any]:
    """
    Offline integrity check of a .bbpack.zip without unpacking to disk.

    Compares each pack_manifest file entry to the zip member digest.
    Requires hole_map.json in the pack (absent fails closed; empty is a different claim).
    ok=true means digests matched and hole map was present — not PASS / not complete.
    """
    zip_path = Path(zip_path).resolve()
    if not zip_path.is_file():
        raise BlackBoxError(f"pack zip missing: {zip_path}")

    mismatches: list[dict[str, Any]] = []
    missing: list[str] = []
    checked = 0
    hole_map: dict[str, Any] = {
        "present": False,
        "listed_in_manifest": False,
        "parse_ok": False,
        "residual_count": None,
        "empty": False,
    }
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        if "pack_manifest.json" not in names:
            raise BlackBoxError("refuse: pack missing pack_manifest.json")
        try:
            man = json.loads(zf.read("pack_manifest.json").decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BlackBoxError(f"unreadable pack_manifest.json: {exc}") from exc
        if man.get("schema") != PACK_SCHEMA:
            raise BlackBoxError(f"refuse: unknown pack schema: {man.get('schema')!r}")
        files = man.get("files")
        if not isinstance(files, list) or not files:
            raise BlackBoxError("refuse: pack_manifest.files empty or invalid")

        listed_names = {
            str(e.get("name") or "")
            for e in files
            if isinstance(e, dict)
        }
        hole_map["listed_in_manifest"] = "hole_map.json" in listed_names
        if "hole_map.json" not in names:
            missing.append("hole_map.json")
            hole_map["present"] = False
        else:
            hole_raw = zf.read("hole_map.json")
            hole_map = {**hole_map, **_hole_map_coverage(hole_raw)}
            if not hole_map.get("listed_in_manifest"):
                missing.append("hole_map.json (not listed in pack_manifest.files)")

        for entry in files:
            if not isinstance(entry, dict):
                mismatches.append({"name": "?", "error": "non-object file entry"})
                continue
            name = str(entry.get("name") or "")
            if not name or "/" in name or "\\" in name or name.startswith(".."):
                mismatches.append({"name": name or "?", "error": "unsafe or empty name"})
                continue
            if name not in names:
                missing.append(name)
                continue
            data = zf.read(name)
            got = sha256_hex(data)
            expect = str(entry.get("sha256") or "")
            checked += 1
            if got != expect or int(entry.get("bytes") or -1) != len(data):
                mismatches.append(
                    {
                        "name": name,
                        "expected_sha256": expect,
                        "got_sha256": got,
                        "expected_bytes": entry.get("bytes"),
                        "got_bytes": len(data),
                    }
                )

    coverage_ok = bool(
        hole_map.get("present")
        and hole_map.get("listed_in_manifest")
        and hole_map.get("parse_ok")
    )
    ok = not mismatches and not missing and coverage_ok
    return {
        "ok": ok,
        "ready": False,
        "schema": "dup.blackbox.pack_verify/1",
        "pack_schema": PACK_SCHEMA,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "path": str(zip_path),
        "sha256": sha256_hex(zip_path.read_bytes()),
        "session_id": man.get("session_id"),
        "tip_hash": man.get("tip_hash"),
        "seal_sha256": man.get("seal_sha256"),
        "checked": checked,
        "missing": missing,
        "mismatches": mismatches,
        "hole_map": hole_map,
        "handoff": {
            "digest_match": not mismatches
            and not any(not str(m).startswith("hole_map") for m in missing),
            "hole_map_present": bool(hole_map.get("present")),
            "hole_map_empty": bool(hole_map.get("empty")),
            "residual_count": hole_map.get("residual_count"),
            "headline": (
                "digests="
                + (
                    "match"
                    if (
                        not mismatches
                        and not any(not str(m).startswith("hole_map") for m in missing)
                    )
                    else "FAIL"
                )
                + "; hole_map="
                + (
                    "ABSENT"
                    if not hole_map.get("present")
                    else (
                        "EMPTY (residual=0)"
                        if hole_map.get("empty")
                        else f"residual={hole_map.get('residual_count')}"
                    )
                )
                + "; sealed!=complete"
            ),
        },
        "honesty": (
            "Pack verify checks zip member digests against pack_manifest.json and "
            "requires hole_map.json (fail-closed if absent). "
            "Empty hole map (residual_count=0) != absent map. "
            "ok=true means listed digests matched and coverage receipt was present — "
            "not PASS / not soak / not authentic / not complete."
        ),
    }


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_pack_verify_html(data: dict[str, Any]) -> str:
    """Minimal HTML pack-verify report — honesty + holes as loud as digests; never PASS."""
    mismatches = data.get("mismatches") or []
    missing = data.get("missing") or []
    handoff = data.get("handoff") or {}
    hole_map = data.get("hole_map") or {}
    mm_rows = "".join(
        "<tr>"
        f"<td>{_esc(m.get('name'))}</td>"
        f"<td><code>{_esc(str(m.get('expected_sha256') or m.get('error') or '')[:24])}…</code></td>"
        f"<td><code>{_esc(str(m.get('got_sha256') or '')[:24])}…</code></td>"
        "</tr>"
        for m in mismatches
    )
    missing_lis = "".join(f"<li><code>{_esc(n)}</code></li>" for n in missing)
    holes_loud = (
        "ABSENT — coverage claim missing (fail-closed)"
        if not hole_map.get("present")
        else (
            "EMPTY (residual_count=0) — checked, nothing listed missing"
            if hole_map.get("empty")
            else f"residual_count={_esc(hole_map.get('residual_count'))} — sealed != complete"
        )
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox pack-verify — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:1rem;margin:1rem 0;}}
.card{{border:1px solid #2c3a4a;border-radius:10px;padding:1rem;background:#18212b;}}
.card h2{{margin:0 0 0.5rem;font-size:1rem;}}
.loud{{font-size:1.25rem;font-weight:700;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
.ok{{color:#67e8f9;}}.bad{{color:#f07178;}}
@media (max-width:720px){{.grid{{grid-template-columns:1fr;}}}}
</style></head><body>
<h1>DUP BlackBox pack-verify</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="loud">{_esc(handoff.get("headline") or "sealed!=complete")}</p>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill {'ok' if data.get('ok') else 'bad'}">ok={_esc(data.get("ok"))}</span>
<span class="pill">checked={_esc(data.get("checked"))}</span></p>
<div class="grid">
  <div class="card">
    <h2>Integrity (digests)</h2>
    <p class="loud {'ok' if data.get('ok') and not mismatches else 'bad'}">
      {"MATCH" if not mismatches and data.get("ok") else "FAIL / incomplete"}
    </p>
    <p class="muted">ok=true on digests alone never means complete.</p>
  </div>
  <div class="card">
    <h2>Coverage (hole map)</h2>
    <p class="loud {'ok' if hole_map.get('present') else 'bad'}">{_esc(holes_loud)}</p>
    <p class="muted">Absent != empty. Empty says checked; absent says nothing.</p>
  </div>
</div>
<p>session {_esc(data.get("session_id"))}<br/>
<code class="muted">{_esc(data.get("path"))}</code><br/>
zip sha256=<code>{_esc(str(data.get("sha256") or "")[:32])}…</code></p>
<h2>mismatches</h2>
<table>
<thead><tr><th>name</th><th>expected</th><th>got</th></tr></thead>
<tbody>
{mm_rows or "<tr><td colspan='3' class='muted'>(none)</td></tr>"}
</tbody>
</table>
<h2>missing</h2>
<ul>{missing_lis or "<li class='muted'>(none)</li>"}</ul>
</body></html>
"""


def write_pack_verify(
    zip_path: Path,
    dest: Path,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    """Run pack-verify and write JSON or HTML beside the zip."""
    data = verify_pack(zip_path)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_pack_verify_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data


def list_pack(zip_path: Path) -> dict[str, Any]:
    """
    Offline inventory of a .bbpack.zip from pack_manifest.json (no digest check).

    ok=true means the manifest was readable — not that digests match.
    Use pack-verify for integrity. Listing != PASS / != authentic.
    """
    zip_path = Path(zip_path).resolve()
    if not zip_path.is_file():
        raise BlackBoxError(f"pack zip missing: {zip_path}")

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        if "pack_manifest.json" not in names:
            raise BlackBoxError("refuse: pack missing pack_manifest.json")
        try:
            man = json.loads(zf.read("pack_manifest.json").decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BlackBoxError(f"unreadable pack_manifest.json: {exc}") from exc
        if man.get("schema") != PACK_SCHEMA:
            raise BlackBoxError(f"refuse: unknown pack schema: {man.get('schema')!r}")
        files = man.get("files")
        if not isinstance(files, list):
            raise BlackBoxError("refuse: pack_manifest.files missing or invalid")

        listed: list[dict[str, Any]] = []
        for entry in files:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "")
            listed.append(
                {
                    "name": name,
                    "bytes": entry.get("bytes"),
                    "sha256": entry.get("sha256"),
                    "in_zip": bool(name) and name in names,
                }
            )

    return {
        "ok": True,
        "ready": False,
        "schema": "dup.blackbox.pack_list/1",
        "pack_schema": PACK_SCHEMA,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "path": str(zip_path),
        "zip_sha256": sha256_hex(zip_path.read_bytes()),
        "session_id": man.get("session_id"),
        "tip_hash": man.get("tip_hash"),
        "seal_sha256": man.get("seal_sha256"),
        "count": len(listed),
        "files": listed,
        "zip_members": sorted(names),
        "honesty": (
            "Pack list reads pack_manifest.json inventory only — no digest check. "
            "ok=true means the manifest was readable. Use pack-verify for integrity. "
            "Listing != PASS / != soak / != authentic."
        ),
    }


def render_pack_list_html(data: dict[str, Any]) -> str:
    """Minimal HTML pack-list inventory — honesty banner first; never paints PASS."""
    rows = "".join(
        "<tr>"
        f"<td><code>{_esc(f.get('name'))}</code></td>"
        f"<td>{_esc(f.get('bytes'))}</td>"
        f"<td><code>{_esc(str(f.get('sha256') or '')[:16])}…</code></td>"
        f"<td>{_esc(f.get('in_zip'))}</td>"
        "</tr>"
        for f in (data.get("files") or [])
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox pack-list — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox pack-list</h1>
<div class="banner">{_esc(data.get("honesty") or data.get("error"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">ok={_esc(data.get("ok"))}</span>
<span class="pill">count={_esc(data.get("count", 0))}</span></p>
<p class="muted">path <code>{_esc(data.get("path"))}</code><br/>
session <code>{_esc(data.get("session_id"))}</code> ·
seal <code>{_esc(str(data.get("seal_sha256") or "")[:16])}…</code></p>
<table>
<thead><tr><th>name</th><th>bytes</th><th>sha256</th><th>in_zip</th></tr></thead>
<tbody>
{rows or "<tr><td colspan='4' class='muted'>(none)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_pack_list(
    zip_path: Path,
    dest: Path,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    """Write pack-list inventory as JSON or HTML. Listing != verify / != PASS."""
    data = list_pack(zip_path)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_pack_list_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
