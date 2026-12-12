"""Stable MCP stub tool catalog listing — inventory only, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox import __version__


def build_tools_catalog() -> dict[str, Any]:
    """List stub MCP tool names/descriptions for operator inspection."""
    from dup_blackbox.mcp_shim import _stub_tools

    tools = _stub_tools()
    return {
        "schema": "dup.blackbox.tools/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "version": __version__,
        "count": len(tools),
        "tools": [{"name": t["name"], "description": t.get("description")} for t in tools],
        "honesty": (
            "Stable MCP stub tool surface for v0.2.x. "
            "Listing tools ≠ PASS / ≠ soak. Sibling MCP catalogs stay separate."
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


def render_html(data: dict[str, Any]) -> str:
    """Minimal HTML tools catalog — honesty banner first; never paints PASS."""
    rows = "".join(
        "<tr>"
        f"<td><code>{_esc(t.get('name'))}</code></td>"
        f"<td>{_esc(t.get('description'))}</td>"
        "</tr>"
        for t in (data.get("tools") or [])
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox tools — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox tools</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">v{_esc(data.get("version"))}</span>
<span class="pill">count={_esc(data.get("count"))}</span></p>
<table>
<thead><tr><th>name</th><th>description</th></tr></thead>
<tbody>
{rows or "<tr><td colspan='2' class='muted'>(none)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_tools_catalog(dest: Path, *, fmt: str = "json") -> dict[str, Any]:
    """Build tools catalog and write JSON or HTML."""
    data = build_tools_catalog()
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
