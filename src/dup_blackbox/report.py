"""Operator session report — summary only, never ready/PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.claims import evaluate_readiness
from dup_blackbox.holes import build_hole_map
from dup_blackbox.journal import SessionJournal
from dup_blackbox.seal import SEAL_NAME, verify_session


def build_report(journal: SessionJournal) -> dict[str, Any]:
    """Assemble a portable session report. ready always false."""
    meta = journal.read_meta()
    chain = journal.verify_chain()
    holes = build_hole_map(journal)
    readiness = evaluate_readiness(journal)
    kinds: dict[str, int] = {}
    tools: dict[str, int] = {}
    for ev in journal.iter_events():
        kinds[ev.kind] = kinds.get(ev.kind, 0) + 1
        name = (ev.payload or {}).get("name")
        if name and ev.kind.startswith("mcp.tools."):
            tools[str(name)] = tools.get(str(name), 0) + 1

    verify: dict[str, Any] | None = None
    if (journal.root / SEAL_NAME).is_file():
        try:
            verify = verify_session(journal)
        except Exception as exc:  # noqa: BLE001
            verify = {"ok": False, "error": str(exc), "ready": False}

    return {
        "schema": "dup.blackbox.report/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "session": {
            "path": str(journal.root),
            "session_id": meta.get("session_id"),
            "status": meta.get("status"),
            "label": meta.get("label"),
            "agent": meta.get("agent"),
        },
        "chain": {
            "events": chain.get("events"),
            "tip_hash": chain.get("tip_hash"),
        },
        "kinds": kinds,
        "tools": tools,
        "holes": {
            "residual_count": holes.get("residual_count"),
            "rail_counts": holes.get("rail_counts"),
            "still_attackable": holes.get("still_attackable"),
        },
        "readiness": readiness,
        "verify": verify,
        "honesty": (
            "Report is an operator summary of observed journal state. "
            "Not PASS / not soak / not authentic / not readiness certification."
        ),
    }


def write_report(journal: SessionJournal, dest: Path) -> dict[str, Any]:
    report = build_report(journal)
    dest = dest.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["path"] = str(dest)
    return report
