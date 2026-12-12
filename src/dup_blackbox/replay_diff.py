"""Structural ReplayDiff between two BlackBox journals (inspection only).

Never implies PASS / soak / authentic. Diff is observation delta — not a grade.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from dup_blackbox.holes import build_hole_map
from dup_blackbox.journal import SessionJournal
from dup_blackbox.seal import SEAL_NAME, verify_session


def _tool_pairs(journal: SessionJournal) -> dict[str, dict[str, Any]]:
    calls: dict[str, dict[str, Any]] = {}
    for ev in journal.iter_events():
        if ev.kind not in ("mcp.tools.call", "mcp.tools.result"):
            continue
        cid = str((ev.payload or {}).get("call_id") or "")
        if not cid:
            continue
        row = calls.setdefault(cid, {"call_id": cid, "name": None, "has_call": False, "has_result": False})
        name = (ev.payload or {}).get("name")
        if name:
            row["name"] = name
        if ev.kind == "mcp.tools.call":
            row["has_call"] = True
            row["arguments_digest"] = (ev.payload or {}).get("arguments_digest")
        else:
            row["has_result"] = True
            row["is_error"] = bool((ev.payload or {}).get("is_error"))
            row["result_digest"] = (ev.payload or {}).get("result_digest")
    return calls


def _kind_seq(journal: SessionJournal) -> list[str]:
    return [e.kind for e in journal.iter_events()]


def _seal_snapshot(journal: SessionJournal) -> dict[str, Any]:
    sealed = (journal.root / SEAL_NAME).is_file()
    verify_ok = False
    verify_error: str | None = None
    if sealed:
        try:
            v = verify_session(journal)
            verify_ok = bool(v.get("ok"))
        except Exception as exc:  # noqa: BLE001
            verify_error = str(exc)
    chain = journal.verify_chain()
    return {
        "sealed": sealed,
        "verify_ok": verify_ok,
        "verify_error": verify_error,
        "tip_hash": chain.get("tip_hash"),
        "events": chain.get("events"),
    }


def diff_sessions(left: SessionJournal, right: SessionJournal) -> dict[str, Any]:
    """Compare two sessions. Returns deltas; identical=true only when structurally equal."""
    left_kinds = _kind_seq(left)
    right_kinds = _kind_seq(right)
    left_tools = _tool_pairs(left)
    right_tools = _tool_pairs(right)
    left_ids = set(left_tools)
    right_ids = set(right_tools)

    only_left = sorted(left_ids - right_ids)
    only_right = sorted(right_ids - left_ids)
    shared = sorted(left_ids & right_ids)
    digest_mismatches: list[dict[str, Any]] = []
    for cid in shared:
        a, b = left_tools[cid], right_tools[cid]
        if a.get("arguments_digest") != b.get("arguments_digest") or a.get("result_digest") != b.get(
            "result_digest"
        ):
            digest_mismatches.append(
                {
                    "call_id": cid,
                    "name": a.get("name") or b.get("name"),
                    "left_args": a.get("arguments_digest"),
                    "right_args": b.get("arguments_digest"),
                    "left_result": a.get("result_digest"),
                    "right_result": b.get("result_digest"),
                }
            )

    kind_delta = {
        "left_only_counts": dict(Counter(left_kinds) - Counter(right_kinds)),
        "right_only_counts": dict(Counter(right_kinds) - Counter(left_kinds)),
        "sequence_equal": left_kinds == right_kinds,
    }

    left_holes = build_hole_map(left)
    right_holes = build_hole_map(right)
    left_seal = _seal_snapshot(left)
    right_seal = _seal_snapshot(right)

    tip_equal = left_seal.get("tip_hash") == right_seal.get("tip_hash")
    # Structural identity ignores wall-clock / session_id entropy in tip hashes.
    identical = (
        kind_delta["sequence_equal"]
        and not only_left
        and not only_right
        and not digest_mismatches
    )

    return {
        "schema": "dup.blackbox.diff/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "identical": identical,
        "tip_equal": tip_equal,
        "ready": False,
        "left": {
            "path": str(left.root),
            "session_id": left.read_meta().get("session_id"),
            "seal": left_seal,
            "residual_count": left_holes.get("residual_count"),
        },
        "right": {
            "path": str(right.root),
            "session_id": right.read_meta().get("session_id"),
            "seal": right_seal,
            "residual_count": right_holes.get("residual_count"),
        },
        "kinds": kind_delta,
        "tools": {
            "only_left": only_left,
            "only_right": only_right,
            "digest_mismatches": digest_mismatches,
            "shared": len(shared),
        },
        "honesty": (
            "ReplayDiff is structural observation delta between two journals. "
            "identical=true means matching event kinds + tool digests — "
            "tip_equal is separate (byte-identical chain). Never PASS / never soak."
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


def render_html(diff: dict[str, Any]) -> str:
    """Minimal HTML ReplayDiff — honesty banner first; never paints PASS."""
    left = diff.get("left") or {}
    right = diff.get("right") or {}
    tools = diff.get("tools") or {}
    kinds = diff.get("kinds") or {}
    mismatches = tools.get("digest_mismatches") or []
    mm_rows = "".join(
        "<tr>"
        f"<td>{_esc(m.get('call_id'))}</td>"
        f"<td>{_esc(m.get('name'))}</td>"
        f"<td><code>{_esc(str(m.get('left_args') or '')[:20])}…</code></td>"
        f"<td><code>{_esc(str(m.get('right_args') or '')[:20])}…</code></td>"
        "</tr>"
        for m in mismatches
    )
    only_left = ", ".join(_esc(x) for x in (tools.get("only_left") or [])) or "(none)"
    only_right = ", ".join(_esc(x) for x in (tools.get("only_right") or [])) or "(none)"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox ReplayDiff — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;font-size:0.75rem;}}
</style></head><body>
<h1>DUP BlackBox ReplayDiff</h1>
<div class="banner">{_esc(diff.get("honesty"))}</div>
<p class="muted">generated {_esc(diff.get("generated_utc"))} · ready=false ·
identical=<span class="pill">{_esc(diff.get("identical"))}</span> ·
tip_equal=<span class="pill">{_esc(diff.get("tip_equal"))}</span> ·
sequence_equal=<span class="pill">{_esc(kinds.get("sequence_equal"))}</span></p>
<p>left: {_esc(left.get("session_id"))} residual={_esc(left.get("residual_count"))}<br/>
<code class="muted">{_esc(left.get("path"))}</code></p>
<p>right: {_esc(right.get("session_id"))} residual={_esc(right.get("residual_count"))}<br/>
<code class="muted">{_esc(right.get("path"))}</code></p>
<p>tools only_left: {only_left}<br/>tools only_right: {only_right}<br/>
shared={_esc(tools.get("shared"))} · digest_mismatches={_esc(len(mismatches))}</p>
<table>
<thead><tr><th>call_id</th><th>name</th><th>left args</th><th>right args</th></tr></thead>
<tbody>
{mm_rows or "<tr><td colspan='4' class='muted'>(no digest mismatches)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_diff(
    left: SessionJournal,
    right: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    """Build ReplayDiff and write JSON or HTML for operator inspection."""
    data = diff_sessions(left, right)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
