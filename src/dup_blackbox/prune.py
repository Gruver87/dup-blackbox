"""Session prune — dry-run by default. Soft retention, never silent delete of sealed."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import BlackBoxError
from dup_blackbox.seal import SEAL_NAME

INDEX_NAME = "index.sqlite3"


def _session_age_days(meta: dict[str, Any], path: Path) -> float:
    created = meta.get("created_utc") or meta.get("sealed_utc")
    if isinstance(created, str) and created:
        try:
            # Accept Zulu timestamps written by BlackBox.
            ts = time.strptime(created.replace("Z", ""), "%Y-%m-%dT%H:%M:%S")
            age = time.time() - time.mktime(ts)
            return max(0.0, age / 86400.0)
        except ValueError:
            pass
    mtime = path.stat().st_mtime
    return max(0.0, (time.time() - mtime) / 86400.0)


def plan_prune(
    sessions_root: Path,
    *,
    older_than_days: float,
    include_sealed: bool = False,
) -> dict[str, Any]:
    root = sessions_root.resolve()
    candidates: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    if not root.is_dir():
        return {
            "ok": True,
            "ready": False,
            "dry_run": True,
            "candidates": [],
            "skipped": [],
            "honesty": "No sessions root — nothing to prune.",
        }
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        if child.name == INDEX_NAME or child.name.endswith(".sqlite3"):
            continue
        meta_path = child / "session.json"
        if not meta_path.is_file():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            skipped.append({"path": str(child), "reason": "unreadable session.json"})
            continue
        status = str(meta.get("status") or "")
        sealed = (child / SEAL_NAME).is_file() or status == "sealed"
        age = _session_age_days(meta, child)
        if age < older_than_days:
            skipped.append({"path": str(child), "reason": f"age_days={age:.2f} < {older_than_days}"})
            continue
        if sealed and not include_sealed:
            skipped.append({"path": str(child), "reason": "sealed (pass --include-sealed to consider)"})
            continue
        if status == "recording":
            skipped.append({"path": str(child), "reason": "status=recording"})
            continue
        candidates.append(
            {
                "path": str(child),
                "session_id": meta.get("session_id") or child.name,
                "status": status,
                "sealed": sealed,
                "age_days": round(age, 3),
            }
        )
    return {
        "schema": "dup.blackbox.prune/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": True,
        "ready": False,
        "root": str(root),
        "older_than_days": older_than_days,
        "include_sealed": include_sealed,
        "candidates": candidates,
        "skipped": skipped,
        "honesty": (
            "Prune plan only — dry-run by default. "
            "Deleting sessions is irreversible local cleanup, never PASS."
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


def render_prune_html(plan: dict[str, Any]) -> str:
    """Minimal HTML prune plan — honesty banner first; never paints PASS."""
    candidates = plan.get("candidates") or []
    skipped = plan.get("skipped") or []
    cand_rows = "".join(
        "<tr>"
        f"<td>{_esc(c.get('session_id'))}</td>"
        f"<td>{_esc(c.get('status'))}</td>"
        f"<td>{_esc(c.get('sealed'))}</td>"
        f"<td>{_esc(c.get('age_days'))}</td>"
        f"<td><code>{_esc(c.get('path'))}</code></td>"
        "</tr>"
        for c in candidates
    )
    skip_rows = "".join(
        "<tr>"
        f"<td><code>{_esc(s.get('path'))}</code></td>"
        f"<td>{_esc(s.get('reason'))}</td>"
        "</tr>"
        for s in skipped[:100]
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox prune plan — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;font-size:0.75rem;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
</style></head><body>
<h1>DUP BlackBox prune plan</h1>
<div class="banner">{_esc(plan.get("honesty"))}</div>
<p class="muted">generated {_esc(plan.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill">dry_run={_esc(plan.get("dry_run", True))}</span>
<span class="pill">older_than_days={_esc(plan.get("older_than_days"))}</span>
<span class="pill">include_sealed={_esc(plan.get("include_sealed"))}</span></p>
<p class="muted"><code>{_esc(plan.get("root"))}</code></p>
<p>candidates={_esc(len(candidates))} · skipped={_esc(len(skipped))}</p>
<h2>candidates (DEL?)</h2>
<table>
<thead><tr><th>session_id</th><th>status</th><th>sealed</th><th>age_days</th><th>path</th></tr></thead>
<tbody>
{cand_rows or "<tr><td colspan='5' class='muted'>(none)</td></tr>"}
</tbody>
</table>
<h2>skipped (first 100)</h2>
<table>
<thead><tr><th>path</th><th>reason</th></tr></thead>
<tbody>
{skip_rows or "<tr><td colspan='2' class='muted'>(none)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_prune_plan(
    sessions_root: Path,
    dest: Path,
    *,
    fmt: str = "json",
    older_than_days: float = 30.0,
    include_sealed: bool = False,
) -> dict[str, Any]:
    """Build dry-run prune plan and write JSON or HTML. Never deletes."""
    data = plan_prune(
        sessions_root,
        older_than_days=older_than_days,
        include_sealed=include_sealed,
    )
    data["dry_run"] = True
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_prune_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data


def apply_prune(plan: dict[str, Any], *, confirm: bool) -> dict[str, Any]:
    if not confirm:
        raise BlackBoxError("refuse: prune apply requires --confirm (dry-run is default)")
    deleted: list[str] = []
    errors: list[dict[str, str]] = []
    for row in plan.get("candidates") or []:
        path = Path(str(row.get("path") or ""))
        try:
            if not path.is_dir():
                errors.append({"path": str(path), "error": "missing"})
                continue
            shutil.rmtree(path)
            deleted.append(str(path))
        except OSError as exc:
            errors.append({"path": str(path), "error": str(exc)})
    return {
        "ok": len(errors) == 0,
        "ready": False,
        "deleted": deleted,
        "errors": errors,
        "honesty": "Prune applied locally. Deleted bytes are gone — not a readiness grade.",
    }
