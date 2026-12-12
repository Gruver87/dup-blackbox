"""Optional sibling bridge to DUP ProofPack.

Soft dependency — requires ``proofpack`` on PATH. Never merges MCP servers.
Never claims PASS / authentic / soak.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError
from dup_blackbox.journal import SessionJournal


class ProofPackBridgeError(BlackBoxError):
    """Missing sibling or seal refused."""


def find_proofpack() -> str:
    exe = shutil.which("proofpack")
    if not exe:
        raise ProofPackBridgeError(
            "refuse: proofpack not on PATH — pip install dup-proofpack "
            "(optional sibling; BlackBox seal/verify do not need it)"
        )
    return exe


def seal_session_with_proofpack(
    journal: SessionJournal,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Seal events.jsonl (+ local seal.json if present) via ProofPack CLI.

    BlackBox seal must already exist for honesty pairing; otherwise refuse.
    """
    exe = find_proofpack()
    events = journal.root / "events.jsonl"
    local_seal = journal.root / "seal.json"
    if not events.is_file():
        raise ProofPackBridgeError("refuse: events.jsonl missing")
    if not local_seal.is_file():
        raise ProofPackBridgeError(
            "refuse: run `blackbox seal` first — ProofPack bridge binds a BlackBox seal, "
            "it does not replace it"
        )

    claims = [
        "tool=dup-blackbox",
        "kind=mcp-flight-recorder",
        "note=observed-bytes-only",
    ]
    cmd = [
        exe,
        "seal",
        str(events),
        "--claim",
        claims[0],
        "--claim",
        claims[1],
        "--claim",
        claims[2],
        "--step",
        "blackbox journal sealed",
        "--step",
        "proofpack is sibling not merged MCP",
    ]
    if dry_run:
        cmd.append("--dry-run")

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    note = {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "cmd": cmd[:3] + ["…"],
        "stdout_tail": (proc.stdout or "")[-1200:],
        "stderr_tail": (proc.stderr or "")[-800:],
        "ready": False,
        "honesty": (
            "ProofPack seal of events.jsonl is a sibling artifact. "
            "Not PASS, not soak, not authentic. Does not override BlackBox verify."
        ),
    }
    bridge_path = journal.root / "proofpack_bridge.json"
    bridge_path.write_text(json.dumps(note, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    note["written_json"] = str(bridge_path)
    if proc.returncode != 0:
        raise ProofPackBridgeError(
            f"proofpack seal failed (exit {proc.returncode}): {(proc.stderr or proc.stdout or '')[:400]}"
        )
    return note


def _esc(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_html(note: dict[str, Any]) -> str:
    """Minimal HTML ProofPack bridge report — honesty banner first; never paints PASS."""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox ProofPack bridge — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
pre{{background:#121a22;border:1px solid #2c3a4a;padding:0.75rem;overflow:auto;font-size:0.8rem;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox · ProofPack bridge</h1>
<div class="banner">{_esc(note.get("honesty") or note.get("error"))}</div>
<p class="muted">
<span class="pill">ready=false</span>
<span class="pill">ok={_esc(note.get("ok"))}</span>
<span class="pill">returncode={_esc(note.get("returncode"))}</span>
</p>
<p class="muted">cmd <code>{_esc(" ".join(str(x) for x in (note.get("cmd") or [])))}</code></p>
<h2 class="muted">stdout (tail)</h2>
<pre>{_esc(note.get("stdout_tail") or "(empty)")}</pre>
<h2 class="muted">stderr (tail)</h2>
<pre>{_esc(note.get("stderr_tail") or "(empty)")}</pre>
</body></html>
"""


def write_proofpack_report(note: dict[str, Any], dest: Path, *, fmt: str = "json") -> dict[str, Any]:
    """Write ProofPack bridge note as JSON or HTML. Sibling ≠ PASS / ≠ merged MCP."""
    out = dict(note)
    out.setdefault("schema", "dup.blackbox.proofpack_bridge/1")
    out.setdefault("ready", False)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(out), encoding="utf-8")
    else:
        dest.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out["written"] = str(dest)
    out["format"] = fmt
    return out
