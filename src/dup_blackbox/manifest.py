"""Session manifest — compact machine inventory. Never ready / never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal, sha256_hex
from dup_blackbox.seal import HOLES_NAME, SEAL_NAME

MANIFEST_SCHEMA = "dup.blackbox.manifest/1"

# Core paths we inventory (presence + size + digest). session.json is mutable meta.
_CORE_FILES = ("events.jsonl", "session.json", SEAL_NAME, HOLES_NAME)


def _file_row(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"name": path.name, "present": False}
    data = path.read_bytes()
    return {
        "name": path.name,
        "present": True,
        "bytes": len(data),
        "sha256": sha256_hex(data),
    }


def build_manifest(journal: SessionJournal) -> dict[str, Any]:
    """Compact inventory of a session directory. ready always false."""
    meta = journal.read_meta()
    chain_ok = True
    chain: dict[str, Any]
    try:
        chain = journal.verify_chain()
    except Exception as exc:  # noqa: BLE001 — surface break in inventory
        chain_ok = False
        chain = {"events": 0, "tip_hash": None, "error": str(exc)}

    files = [_file_row(journal.root / name) for name in _CORE_FILES]
    sealed = (journal.root / SEAL_NAME).is_file()
    packs = sorted(p.name for p in journal.root.parent.glob(f"{journal.root.name}*.bbpack.zip"))

    return {
        "schema": MANIFEST_SCHEMA,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": chain_ok,
        "ready": False,
        "session": {
            "path": str(journal.root.resolve()),
            "session_id": meta.get("session_id"),
            "status": meta.get("status"),
            "label": meta.get("label"),
            "agent": meta.get("agent"),
            "created_utc": meta.get("created_utc"),
        },
        "chain": {
            "ok": chain_ok,
            "events": chain.get("events"),
            "tip_hash": chain.get("tip_hash"),
            "error": chain.get("error"),
        },
        "sealed": sealed,
        "files": files,
        "sibling_packs": packs,
        "honesty": (
            "Manifest is a local inventory of observed session files. "
            "Not PASS / not soak / not authentic / not readiness certification."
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


def render_html(manifest: dict[str, Any]) -> str:
    """Minimal HTML inventory — honesty banner first; never paints PASS."""
    sess = manifest.get("session") or {}
    chain = manifest.get("chain") or {}
    files = manifest.get("files") or []
    packs = manifest.get("sibling_packs") or []
    file_rows = "".join(
        "<tr>"
        f"<td>{_esc(f.get('name'))}</td>"
        f"<td>{_esc('yes' if f.get('present') else 'absent')}</td>"
        f"<td>{_esc(f.get('bytes') if f.get('present') else '—')}</td>"
        f"<td><code>{_esc(str(f.get('sha256') or '')[:24] + ('…' if f.get('sha256') else ''))}</code></td>"
        "</tr>"
        for f in files
    )
    pack_list = "".join(f"<li><code>{_esc(p)}</code></li>" for p in packs)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox manifest — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
</style></head><body>
<h1>DUP BlackBox manifest</h1>
<div class="banner">{_esc(manifest.get("honesty"))}</div>
<p class="muted">generated {_esc(manifest.get("generated_utc"))} · ready=false ·
session {_esc(sess.get("session_id"))} · status={_esc(sess.get("status"))} ·
sealed={_esc(manifest.get("sealed"))} · chain_ok={_esc(chain.get("ok"))} ·
events={_esc(chain.get("events"))}</p>
<p class="muted"><code>{_esc(sess.get("path"))}</code></p>
<table>
<thead><tr><th>file</th><th>present</th><th>bytes</th><th>sha256</th></tr></thead>
<tbody>
{file_rows or "<tr><td colspan='4' class='muted'>(no files)</td></tr>"}
</tbody>
</table>
<h2>sibling packs</h2>
<ul>{pack_list or "<li class='muted'>(none)</li>"}</ul>
</body></html>
"""


def write_manifest(
    journal: SessionJournal,
    out: Path | None = None,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    """Build manifest and optionally write JSON or HTML beside the session."""
    data = build_manifest(journal)
    if out is not None:
        dest = Path(out).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "html":
            dest.write_text(render_html(data), encoding="utf-8")
        else:
            dest.write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        data["written"] = str(dest)
        data["format"] = fmt
    return data
