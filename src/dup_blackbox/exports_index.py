"""Post-seal exports index — inspection map only, never PASS."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.journal import SessionJournal

# Known inspection filenames beside a session (not necessarily seal assets).
_SCAN_NAMES: tuple[tuple[str, str], ...] = (
    ("hole_map.html", "hole_map_html"),
    ("manifest.json", "manifest_json"),
    ("manifest.html", "manifest_html"),
    ("readiness.json", "readiness_json"),
    ("readiness.html", "readiness_html"),
    ("report.json", "report_json"),
    ("report.html", "report_html"),
    ("verify.json", "verify_json"),
    ("verify.html", "verify_html"),
    ("cassette.json", "cassette_json"),
    ("cassette.html", "cassette_html"),
    ("timeline.json", "timeline_json"),
    ("timeline.html", "timeline_html"),
    ("notes.json", "notes_json"),
    ("notes.html", "notes_html"),
    ("gaps.json", "gaps_json"),
    ("gaps.html", "gaps_html"),
    ("claims.json", "claims_json"),
    ("claims.html", "claims_html"),
    ("proofpack_bridge.json", "proofpack_bridge_json"),
    ("proofpack_bridge.html", "proofpack_bridge_html"),
    ("summary.json", "summary_json"),
    ("summary.html", "summary_html"),
    ("kinds.json", "kinds_json"),
    ("kinds.html", "kinds_html"),
    ("recent.json", "recent_json"),
    ("recent.html", "recent_html"),
    ("pairs.json", "pairs_json"),
    ("pairs.html", "pairs_html"),
    ("failures.json", "failures_json"),
    ("failures.html", "failures_html"),
    ("invoked.json", "invoked_json"),
    ("invoked.html", "invoked_html"),
    ("tags.json", "tags_json"),
    ("tags.html", "tags_html"),
    ("span.json", "span_json"),
    ("span.html", "span_html"),
    ("find.json", "find_json"),
    ("find.html", "find_html"),
    ("dupes.json", "dupes_json"),
    ("dupes.html", "dupes_html"),
    ("latency.json", "latency_json"),
    ("latency.html", "latency_html"),
    ("search.json", "search_json"),
    ("search.html", "search_html"),
    ("exports_index.json", "exports_index_json"),
    ("exports_index.html", "exports_index_html"),
)


def scan_session_exports(journal: SessionJournal) -> dict[str, Any]:
    """Build an exports map from files present on disk (no reseal)."""
    exports: dict[str, Any] = {"ready": False}
    root = journal.root
    for name, key in _SCAN_NAMES:
        p = root / name
        if p.is_file():
            exports[key] = str(p.resolve())
    # Prefer counts from existing exports_index.json / notes.json when present.
    for count_file, count_key, field in (
        ("notes.json", "notes_count", "matched"),
        ("gaps.json", "gaps_count", "matched"),
        ("claims.json", "claims_count", "matched"),
        ("failures.json", "failures_count", "matched"),
        ("invoked.json", "distinct_tools", "distinct_tools"),
        ("tags.json", "distinct_tags", "distinct_tags"),
        ("span.json", "span_events", "events"),
        ("span.json", "span_duration_sec", "duration_sec"),
        ("dupes.json", "dupes_count", "matched"),
        ("latency.json", "latency_count", "matched"),
        ("latency.json", "latency_median_sec", "summary"),
        ("verify.json", "verify_ok", "ok"),
    ):
        p = root / count_file
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if count_key == "verify_ok":
            exports[count_key] = bool(data.get(field))
        elif count_key == "span_duration_sec":
            raw = data.get(field)
            exports[count_key] = None if raw is None else float(raw)
        elif count_key == "latency_median_sec":
            summary = data.get(field) if field == "summary" else data.get("summary")
            raw = (summary or {}).get("median_sec") if isinstance(summary, dict) else None
            exports[count_key] = None if raw is None else float(raw)
        else:
            exports[count_key] = int(data.get(field) or 0)
    exports["honesty"] = (
        "Scanned on-disk inspection files — not a reseal. "
        "ready remains false. Seal ≠ PASS."
    )
    return exports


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
    # Numeric / boolean inventory fields (not filesystem paths).
    count_keys = {
        "verify_ok",
        "proofpack_ok",
        "distinct_kinds",
        "distinct_tools",
        "distinct_tags",
        "recent_returned",
        "pairs_unmatched",
        "pairs_orphans",
        "span_events",
        "span_duration_sec",
        "latency_median_sec",
        "exports_file_count",
    }
    files: list[dict[str, Any]] = []
    counts: dict[str, Any] = {}
    for key, value in (exports or {}).items():
        if key in skip:
            continue
        if key.endswith("_count") or key in count_keys or isinstance(value, (int, float, bool)):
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


def write_session_exports_index(
    journal: SessionJournal,
    dest: Path | None = None,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    """Scan session dir and write exports_index (JSON and/or via dest)."""
    exports = scan_session_exports(journal)
    meta = journal.read_meta()
    if dest is None:
        dest = journal.root / ("exports_index.html" if fmt == "html" else "exports_index.json")
    data = write_exports_index(
        exports,
        dest,
        fmt=fmt,
        session_id=str(meta.get("session_id") or ""),
        path=str(journal.root),
    )
    # Always refresh the pair so operators get both views.
    other_fmt = "json" if fmt == "html" else "html"
    other_dest = journal.root / ("exports_index.html" if other_fmt == "html" else "exports_index.json")
    other = write_exports_index(
        exports,
        other_dest,
        fmt=other_fmt,
        session_id=str(meta.get("session_id") or ""),
        path=str(journal.root),
    )
    data["pair_written"] = other.get("written")
    data["scanned"] = True
    return data
