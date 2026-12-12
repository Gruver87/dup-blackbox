"""Post-seal exports index — inspection map only, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_exports_index(
    exports: dict[str, Any],
    *,
    session_id: str | None = None,
    path: str | None = None,
) -> dict[str, Any]:
    """Normalize seal exports into a stable inspection index."""
    skip = {"honesty", "ready"}
    files: list[dict[str, Any]] = []
    counts: dict[str, Any] = {}
    for key, value in (exports or {}).items():
        if key in skip:
            continue
        if key.endswith("_count") or key in {"verify_ok"}:
            counts[key] = value
            continue
        if value is None or value == "":
            continue
        files.append({"key": key, "path": str(value)})
    files.sort(key=lambda row: str(row.get("key") or ""))
    return {
        "schema": "dup.blackbox.exports_index/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session_id": session_id,
        "path": path,
        "counts": counts,
        "files": files,
        "file_count": len(files),
        "honesty": (
            "Exports index maps post-seal inspection files only — not seal assets. "
            "ready remains false. Seal ≠ PASS. verify_ok ≠ PASS."
        ),
    }


def render_html(data: dict[str, Any]) -> str:
    counts = data.get("counts") or {}
    count_bits = " · ".join(f"{_esc(k)}={_esc(v)}" for k, v in sorted(counts.items()))
    rows = data.get("files") or []
    body = "".join(
        "<tr>"
        f"<td><code>{_esc(r.get('key'))}</code></td>"
        f"<td><code>{_esc(r.get('path'))}</code></td>"
        "</tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox exports index — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
</style></head><body>
<h1>DUP BlackBox exports index</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} · ready=false ·
session {_esc(data.get("session_id"))} · files={_esc(data.get("file_count"))}<br/>
{count_bits or "(no counts)"}</p>
<table>
<thead><tr><th>Key</th><th>Path</th></tr></thead>
<tbody>
{body or "<tr><td colspan='2' class='muted'>(no export files)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_exports_index(
    exports: dict[str, Any],
    dest: Path,
    *,
    fmt: str = "json",
    session_id: str | None = None,
    path: str | None = None,
) -> dict[str, Any]:
    data = build_exports_index(exports, session_id=session_id, path=path)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
