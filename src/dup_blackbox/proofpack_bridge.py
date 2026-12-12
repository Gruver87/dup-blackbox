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
    if proc.returncode != 0:
        raise ProofPackBridgeError(
            f"proofpack seal failed (exit {proc.returncode}): {(proc.stderr or proc.stdout or '')[:400]}"
        )
    return note
