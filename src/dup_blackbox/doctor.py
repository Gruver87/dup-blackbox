"""Doctor inventory — never PASS / never soak."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox import __version__
from dup_blackbox.index import INDEX_NAME, default_index_path
from dup_blackbox.seal import SEAL_NAME


def run_doctor(*, sessions_root: Path, deep: bool = False) -> dict[str, Any]:
    from dup_blackbox.mcp_shim import _stub_tools

    root = sessions_root.resolve()
    tools = _stub_tools()
    data: dict[str, Any] = {
        "schema": "dup.blackbox.doctor/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "version": __version__,
        "default_sessions": str(root),
        "sessions_root_exists": root.is_dir(),
        "tools": len(tools),
        "ready": False,
        "honesty": "Doctor is inventory only — not PASS / not soak.",
    }
    if not deep:
        return data

    sessions = 0
    sealed = 0
    recording = 0
    notes = 0
    gaps = 0
    claims = 0
    failures = 0
    tool_names: set[str] = set()
    note_tags: set[str] = set()
    events = 0
    broken: list[dict[str, str]] = []
    if root.is_dir():
        for child in sorted(root.iterdir()):
            if not child.is_dir() or child.name.endswith(".sqlite3"):
                continue
            meta_path = child / "session.json"
            if not meta_path.is_file():
                continue
            sessions += 1
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                broken.append({"path": str(child), "error": str(exc)})
                continue
            status = str(meta.get("status") or "")
            if status == "recording":
                recording += 1
            if (child / SEAL_NAME).is_file() or status == "sealed":
                sealed += 1
            try:
                from dup_blackbox.journal import SessionJournal

                journal = SessionJournal.open(child)
                journal.verify_chain()
                for e in journal.iter_events():
                    events += 1
                    if e.kind == "operator.note":
                        notes += 1
                    elif e.kind == "capture.gap":
                        gaps += 1
                    elif e.kind == "claim.assert":
                        claims += 1
                    payload = e.payload if isinstance(e.payload, dict) else {}
                    if e.kind == "mcp.tools.result" and bool(payload.get("is_error")):
                        failures += 1
                    elif e.kind.endswith(".error") or e.kind == "mcp.tools.error":
                        failures += 1
                    if e.kind in ("mcp.tools.call", "mcp.tools.result"):
                        name = str(payload.get("name") or "").strip()
                        if name:
                            tool_names.add(name)
                    if e.kind == "operator.note":
                        tag = str(payload.get("tag") or "").strip()
                        if tag:
                            note_tags.add(tag)
            except Exception as exc:  # noqa: BLE001
                broken.append({"path": str(child), "error": str(exc)})

    idx = default_index_path(root)
    data["deep"] = {
        "sessions": sessions,
        "sealed": sealed,
        "recording": recording,
        "events": events,
        "notes": notes,
        "gaps": gaps,
        "claims": claims,
        "failures": failures,
        "distinct_tools": len(tool_names),
        "distinct_tags": len(note_tags),
        "broken_chains": broken,
        "index_present": idx.is_file(),
        "index_path": str(idx),
        "index_name": INDEX_NAME,
    }
    data["ok"] = len(broken) == 0
    data["honesty"] = (
        "Deep doctor inventories local sessions/index. "
        "ok=true means no broken chains found in scan — not product PASS / not soak."
    )
    return data


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_html(data: dict[str, Any]) -> str:
    """Minimal HTML doctor inventory — honesty banner first; never paints PASS."""
    deep = data.get("deep") or {}
    broken = deep.get("broken_chains") or []
    broken_rows = "".join(
        "<tr>"
        f"<td><code>{_esc(b.get('path'))}</code></td>"
        f"<td>{_esc(b.get('error'))}</td>"
        "</tr>"
        for b in broken
    )
    deep_block = ""
    if deep:
        deep_block = f"""
<p>deep · sessions={_esc(deep.get("sessions"))} · sealed={_esc(deep.get("sealed"))} ·
recording={_esc(deep.get("recording"))} · events={_esc(deep.get("events"))} ·
notes={_esc(deep.get("notes"))} · gaps={_esc(deep.get("gaps"))} ·
claims={_esc(deep.get("claims"))} · failures={_esc(deep.get("failures"))} ·
tools={_esc(deep.get("distinct_tools"))} · tags={_esc(deep.get("distinct_tags"))} ·
broken={_esc(len(broken))} ·
index_present={_esc(deep.get("index_present"))}</p>
<p class="muted"><code>{_esc(deep.get("index_path"))}</code></p>
<h2>broken_chains</h2>
<table>
<thead><tr><th>path</th><th>error</th></tr></thead>
<tbody>
{broken_rows or "<tr><td colspan='2' class='muted'>(none)</td></tr>"}
</tbody>
</table>
"""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox doctor — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox doctor</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">ok={_esc(data.get("ok"))}</span>
<span class="pill">v{_esc(data.get("version"))}</span>
<span class="pill">tools={_esc(data.get("tools"))}</span></p>
<p>sessions root exists={_esc(data.get("sessions_root_exists"))}<br/>
<code class="muted">{_esc(data.get("default_sessions"))}</code></p>
{deep_block or "<p class='muted'>shallow inventory — pass --deep for session scan</p>"}
</body></html>
"""


def write_doctor(
    sessions_root: Path,
    dest: Path,
    *,
    fmt: str = "json",
    deep: bool = False,
) -> dict[str, Any]:
    """Build doctor inventory and write JSON or HTML."""
    data = run_doctor(sessions_root=sessions_root, deep=deep)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data


def run_health(*, sessions_root: Path) -> dict[str, Any]:
    """Process liveness + shallow counts. Health ≠ doctor deep / ≠ PASS."""
    from dup_blackbox.mcp_shim import _stub_tools
    from dup_blackbox.policy import POLICY_PROFILES

    root = sessions_root.resolve()
    sessions = 0
    if root.is_dir():
        for child in sorted(root.iterdir()):
            if child.is_dir() and (child / "session.json").is_file():
                sessions += 1
    tools = _stub_tools()
    return {
        "schema": "dup.blackbox.health/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "version": __version__,
        "sessions_root": str(root),
        "sessions_root_exists": root.is_dir(),
        "sessions": sessions,
        "tools": len(tools),
        "policy_profiles": sorted(POLICY_PROFILES.keys()),
        "honesty": (
            "Health is process liveness plus shallow session/tool counts. "
            "Not PASS / not soak / not authentic. Use doctor --deep for inventory scan."
        ),
    }


def render_health_html(data: dict[str, Any]) -> str:
    """Minimal HTML health report — honesty banner first; never paints PASS."""
    profiles = ", ".join(_esc(p) for p in (data.get("policy_profiles") or []))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox health — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
code{{color:#67e8f9;}}
</style></head><body>
<h1>DUP BlackBox health</h1>
<div class="banner">{_esc(data.get("honesty") or data.get("error"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">ok={_esc(data.get("ok"))}</span>
<span class="pill">v{_esc(data.get("version"))}</span>
<span class="pill">sessions={_esc(data.get("sessions", 0))}</span>
<span class="pill">tools={_esc(data.get("tools", 0))}</span></p>
<p class="muted">sessions root exists={_esc(data.get("sessions_root_exists"))}<br/>
<code>{_esc(data.get("sessions_root"))}</code></p>
<p class="muted">policy profiles: {profiles or "—"}</p>
</body></html>
"""


def write_health(
    sessions_root: Path,
    dest: Path,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    """Write health report as JSON or HTML. Health ≠ PASS."""
    data = run_health(sessions_root=sessions_root)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_health_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
