"""Session seal — SHA-256 manifest of observed files. Not C2PA / not authentic."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from dup_blackbox.errors import SealError
from dup_blackbox.holes import build_hole_map
from dup_blackbox.journal import SessionJournal, sha256_hex

SEAL_NAME = "seal.json"
HOLES_NAME = "hole_map.json"


def _file_digest(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {"name": path.name, "bytes": len(data), "sha256": sha256_hex(data)}


def seal_session(journal: SessionJournal, *, skip_proofpack: bool = False) -> dict[str, Any]:
    """Write seal.json + hole_map.json. Refuses if chain broken.

    skip_proofpack: skip soft sibling dry-run (faster; still writes refuse note).
    """
    chain = journal.verify_chain()
    holes = build_hole_map(journal)
    (journal.root / HOLES_NAME).write_text(
        json.dumps(holes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    # Integrity core is events + hole map. session.json is mutable metadata (status fields).
    assets = []
    for name in ("events.jsonl", HOLES_NAME):
        p = journal.root / name
        if not p.is_file():
            raise SealError(f"missing {name}")
        assets.append(_file_digest(p))
    seal = {
        "schema": "dup.blackbox.seal/1",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "session_id": journal.read_meta().get("session_id"),
        "tip_hash": chain["tip_hash"],
        "events": chain["events"],
        "assets": assets,
        "residual_count": holes["residual_count"],
        "rail_counts": holes["rail_counts"],
        "honesty": (
            "Seal binds events.jsonl + hole_map.json digests only. "
            "Not PASS, not soak, not authentic, not C2PA. "
            "ready is never implied by seal presence."
        ),
        "ready": False,
    }
    seal_hash = sha256_hex(
        json.dumps(
            {k: seal[k] for k in ("schema", "session_id", "tip_hash", "events", "assets")},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    seal["seal_sha256"] = seal_hash
    (journal.root / SEAL_NAME).write_text(json.dumps(seal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Do not append to events.jsonl after hashing it — that would invalidate the seal.
    meta = journal.read_meta()
    meta["status"] = "sealed"
    meta["seal_sha256"] = seal_hash
    meta["sealed_utc"] = seal["created_utc"]
    meta["residual_count"] = holes["residual_count"]
    journal.write_meta(meta)
    # Inspection exports beside the seal (not seal assets) — write after status=sealed.
    from dup_blackbox.cassette import export_cassette
    from dup_blackbox.claims import write_claims, write_readiness
    from dup_blackbox.exports_index import write_exports_index
    from dup_blackbox.gaps import write_gaps
    from dup_blackbox.holes import render_html as render_holes_html
    from dup_blackbox.manifest import write_manifest
    from dup_blackbox.notes import write_notes
    from dup_blackbox.proofpack_bridge import (
        ProofPackBridgeError,
        seal_session_with_proofpack,
        write_proofpack_report,
    )
    from dup_blackbox.report import write_report
    from dup_blackbox.kinds import write_kinds
    from dup_blackbox.failures import write_failures
    from dup_blackbox.invoked import write_invoked
    from dup_blackbox.pairs import write_pairs
    from dup_blackbox.recent import write_recent
    from dup_blackbox.summary import write_summary
    from dup_blackbox.dupes import write_dupes
    from dup_blackbox.latency import write_latency
    from dup_blackbox.span import write_span
    from dup_blackbox.tags import write_tags
    from dup_blackbox.timeline import write_timeline

    man = write_manifest(journal, journal.root / "manifest.json")
    man_html = write_manifest(journal, journal.root / "manifest.html", fmt="html")
    seal["manifest"] = {
        "path": man.get("written"),
        "html": man_html.get("written"),
        "schema": man.get("schema"),
        "ready": False,
    }
    # hole_map.json is already a seal asset; HTML is display-only and must not rewrite JSON.
    holes_html = journal.root / "hole_map.html"
    holes_html.write_text(render_holes_html(holes), encoding="utf-8")
    ready_html = write_readiness(journal, journal.root / "readiness.html", fmt="html")
    ready_json = write_readiness(journal, journal.root / "readiness.json", fmt="json")
    report_html = write_report(journal, journal.root / "report.html", fmt="html")
    report_json = write_report(journal, journal.root / "report.json", fmt="json")
    verify_html = write_verify(journal, journal.root / "verify.html", fmt="html")
    verify_json = write_verify(journal, journal.root / "verify.json", fmt="json")
    cass_json = export_cassette(journal, journal.root / "cassette.json", fmt="json")
    cass_html = export_cassette(journal, journal.root / "cassette.html", fmt="html")
    tl_json = write_timeline(journal, journal.root / "timeline.json", fmt="json")
    tl_html = write_timeline(journal, journal.root / "timeline.html", fmt="html")
    notes_json = write_notes(journal, journal.root / "notes.json", fmt="json")
    notes_html = write_notes(journal, journal.root / "notes.html", fmt="html")
    gaps_json = write_gaps(journal, journal.root / "gaps.json", fmt="json")
    gaps_html = write_gaps(journal, journal.root / "gaps.html", fmt="html")
    claims_json = write_claims(journal, journal.root / "claims.json", fmt="json")
    claims_html = write_claims(journal, journal.root / "claims.html", fmt="html")
    summary_json = write_summary(journal, journal.root / "summary.json", fmt="json")
    summary_html = write_summary(journal, journal.root / "summary.html", fmt="html")
    kinds_json = write_kinds(journal, journal.root / "kinds.json", fmt="json")
    kinds_html = write_kinds(journal, journal.root / "kinds.html", fmt="html")
    recent_json = write_recent(journal, journal.root / "recent.json", fmt="json", limit=50)
    recent_html = write_recent(journal, journal.root / "recent.html", fmt="html", limit=50)
    pairs_json = write_pairs(journal, journal.root / "pairs.json", fmt="json")
    pairs_html = write_pairs(journal, journal.root / "pairs.html", fmt="html")
    failures_json = write_failures(journal, journal.root / "failures.json", fmt="json")
    failures_html = write_failures(journal, journal.root / "failures.html", fmt="html")
    invoked_json = write_invoked(journal, journal.root / "invoked.json", fmt="json")
    invoked_html = write_invoked(journal, journal.root / "invoked.html", fmt="html")
    tags_json = write_tags(journal, journal.root / "tags.json", fmt="json")
    tags_html = write_tags(journal, journal.root / "tags.html", fmt="html")
    span_json = write_span(journal, journal.root / "span.json", fmt="json")
    span_html = write_span(journal, journal.root / "span.html", fmt="html")
    dupes_json = write_dupes(journal, journal.root / "dupes.json", fmt="json")
    dupes_html = write_dupes(journal, journal.root / "dupes.html", fmt="html")
    latency_json = write_latency(journal, journal.root / "latency.json", fmt="json")
    latency_html = write_latency(journal, journal.root / "latency.html", fmt="html")

    # Soft sibling: dry-run ProofPack bridge — refuse must not fail BlackBox seal.
    proofpack_meta: dict[str, Any]
    if skip_proofpack:
        refuse = {
            "ok": False,
            "ready": False,
            "dry_run": True,
            "skipped": True,
            "error": "skip_proofpack=true — soft bridge not attempted",
            "honesty": (
                "ProofPack soft bridge skipped by operator flag. "
                "BlackBox seal still valid. Sibling ≠ PASS / ≠ merged MCP."
            ),
        }
        pp_json = write_proofpack_report(
            refuse, journal.root / "proofpack_bridge.json", fmt="json"
        )
        pp_html = write_proofpack_report(
            refuse, journal.root / "proofpack_bridge.html", fmt="html"
        )
        proofpack_meta = {
            "ok": False,
            "dry_run": True,
            "skipped": True,
            "json": pp_json.get("written"),
            "html": pp_html.get("written"),
            "ready": False,
        }
    else:
        try:
            pp_note = seal_session_with_proofpack(journal, dry_run=True)
            pp_html = write_proofpack_report(
                pp_note, journal.root / "proofpack_bridge.html", fmt="html"
            )
            proofpack_meta = {
                "ok": bool(pp_note.get("ok")),
                "dry_run": True,
                "json": pp_note.get("written_json"),
                "html": pp_html.get("written"),
                "ready": False,
            }
        except ProofPackBridgeError as exc:
            refuse = {
                "ok": False,
                "ready": False,
                "dry_run": True,
                "error": str(exc),
                "honesty": (
                    "ProofPack soft bridge refused — BlackBox seal still valid. "
                    "Sibling ≠ PASS / ≠ merged MCP."
                ),
            }
            pp_json = write_proofpack_report(
                refuse, journal.root / "proofpack_bridge.json", fmt="json"
            )
            pp_html = write_proofpack_report(
                refuse, journal.root / "proofpack_bridge.html", fmt="html"
            )
            proofpack_meta = {
                "ok": False,
                "dry_run": True,
                "error": str(exc),
                "json": pp_json.get("written"),
                "html": pp_html.get("written"),
                "ready": False,
            }

    exports: dict[str, Any] = {
        "hole_map_html": str(holes_html),
        "manifest_html": man_html.get("written"),
        "readiness_html": ready_html.get("written"),
        "readiness_json": ready_json.get("written"),
        "report_html": report_html.get("path") or report_html.get("written"),
        "report_json": report_json.get("path") or report_json.get("written"),
        "verify_html": verify_html.get("written"),
        "verify_json": verify_json.get("written"),
        "verify_ok": bool(verify_html.get("ok")),
        "cassette_json": cass_json.get("written"),
        "cassette_html": cass_html.get("written"),
        "timeline_json": tl_json.get("written"),
        "timeline_html": tl_html.get("written"),
        "notes_json": notes_json.get("written"),
        "notes_html": notes_html.get("written"),
        "notes_count": int(notes_json.get("matched") or 0),
        "gaps_json": gaps_json.get("written"),
        "gaps_html": gaps_html.get("written"),
        "gaps_count": int(gaps_json.get("matched") or 0),
        "claims_json": claims_json.get("written"),
        "claims_html": claims_html.get("written"),
        "claims_count": int(claims_json.get("matched") or 0),
        "summary_json": summary_json.get("written"),
        "summary_html": summary_html.get("written"),
        "kinds_json": kinds_json.get("written"),
        "kinds_html": kinds_html.get("written"),
        "distinct_kinds": int(kinds_json.get("distinct_kinds") or 0),
        "recent_json": recent_json.get("written"),
        "recent_html": recent_html.get("written"),
        "recent_returned": int(recent_json.get("returned") or 0),
        "pairs_json": pairs_json.get("written"),
        "pairs_html": pairs_html.get("written"),
        "pairs_unmatched": int(pairs_json.get("unmatched_calls") or 0),
        "pairs_orphans": int(pairs_json.get("orphan_results") or 0),
        "failures_json": failures_json.get("written"),
        "failures_html": failures_html.get("written"),
        "failures_count": int(failures_json.get("matched") or 0),
        "invoked_json": invoked_json.get("written"),
        "invoked_html": invoked_html.get("written"),
        "distinct_tools": int(invoked_json.get("distinct_tools") or 0),
        "tags_json": tags_json.get("written"),
        "tags_html": tags_html.get("written"),
        "distinct_tags": int(tags_json.get("distinct_tags") or 0),
        "span_json": span_json.get("written"),
        "span_html": span_html.get("written"),
        "span_events": int(span_json.get("events") or 0),
        "span_duration_sec": span_json.get("duration_sec"),
        "dupes_json": dupes_json.get("written"),
        "dupes_html": dupes_html.get("written"),
        "dupes_count": int(dupes_json.get("matched") or 0),
        "latency_json": latency_json.get("written"),
        "latency_html": latency_html.get("written"),
        "latency_count": int(latency_json.get("matched") or 0),
        "latency_median_sec": (latency_json.get("summary") or {}).get("median_sec"),
        "proofpack_bridge_json": proofpack_meta.get("json"),
        "proofpack_bridge_html": proofpack_meta.get("html"),
        "proofpack_ok": bool(proofpack_meta.get("ok")),
        "ready": False,
        "honesty": (
            "Post-seal HTML/JSON exports are inspection only — not seal assets. "
            "ready remains false. Seal ≠ PASS. verify_ok ≠ PASS. "
            "cassette.json is importable; cassette.html is not. "
            "timeline is observation order — not a readiness grade. "
            "notes/claims are annotation/speech inventory only. "
            "gaps inventory capture.gap — continuity contradicted. "
            "failures inventory tool is_error + *.error kinds — not a grade. "
            "invoked is mcp.tools.* name histogram — not stub catalog / not PASS. "
            "tags is operator.note tag histogram — annotation only / not PASS. "
            "span is first→last event wall-clock inventory — not soak. "
            "dupes lists reused call_ids — capture anomaly inventory / not PASS. "
            "latency is call→result wall-clock deltas — not soak / not PASS. "
            "ProofPack bridge is soft sibling dry-run — missing sibling ≠ seal failure."
        ),
    }
    idx_json = write_exports_index(
        exports,
        journal.root / "exports_index.json",
        fmt="json",
        session_id=str(meta.get("session_id") or ""),
        path=str(journal.root),
    )
    idx_html = write_exports_index(
        exports,
        journal.root / "exports_index.html",
        fmt="html",
        session_id=str(meta.get("session_id") or ""),
        path=str(journal.root),
    )
    exports["exports_index_json"] = idx_json.get("written")
    exports["exports_index_html"] = idx_html.get("written")
    exports["exports_file_count"] = int(idx_json.get("file_count") or 0)
    seal["exports"] = exports
    seal["proofpack"] = proofpack_meta
    return seal


def verify_session(journal: SessionJournal) -> dict[str, Any]:
    """Verify chain + seal asset digests. Never returns ready=true."""
    chain = journal.verify_chain()
    seal_path = journal.root / SEAL_NAME
    if not seal_path.is_file():
        raise SealError("seal.json missing — run seal first")
    try:
        seal = json.loads(seal_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SealError(f"unreadable seal.json: {exc}") from exc
    mismatches: list[dict[str, Any]] = []
    for asset in seal.get("assets") or []:
        name = str(asset.get("name") or "")
        path = journal.root / name
        if not path.is_file():
            mismatches.append({"name": name, "error": "missing"})
            continue
        got = _file_digest(path)
        if got["sha256"] != asset.get("sha256") or got["bytes"] != asset.get("bytes"):
            mismatches.append({"name": name, "expected": asset, "got": got})
    ok = not mismatches and chain["ok"]
    holes = build_hole_map(journal)
    meta = journal.read_meta()
    return {
        "schema": "dup.blackbox.verify/1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": ok,
        "session_id": meta.get("session_id"),
        "path": str(journal.root),
        "chain": chain,
        "seal_sha256": seal.get("seal_sha256"),
        "mismatches": mismatches,
        "residual_count": holes["residual_count"],
        "ready": False,
        "honesty": (
            "ok=true means digests matched at verify time — "
            "not PASS, not soak, not authentic, not readiness."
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


def render_verify_html(data: dict[str, Any]) -> str:
    """Minimal HTML verify report — honesty banner first; never paints PASS."""
    chain = data.get("chain") or {}
    mismatches = data.get("mismatches") or []
    mm_rows = "".join(
        "<tr>"
        f"<td>{_esc(m.get('name'))}</td>"
        f"<td>{_esc(m.get('error') or 'digest mismatch')}</td>"
        "</tr>"
        for m in mismatches
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>DUP BlackBox verify — not PASS</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;background:#0e141b;color:#e7eef6;margin:2rem;}}
.banner{{background:#3a3218;border:1px solid #6b5a22;color:#f5e6b8;padding:0.8rem 1rem;border-radius:10px;}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;font-size:0.85rem;}}
th,td{{border-bottom:1px solid #2c3a4a;padding:0.4rem 0.5rem;text-align:left;vertical-align:top;}}
code{{color:#67e8f9;}}
.muted{{color:#8b9bb0;}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;border:1px solid #2c3a4a;margin-right:0.35rem;}}
.ok{{color:#67e8f9;}}.bad{{color:#f07178;}}
</style></head><body>
<h1>DUP BlackBox verify</h1>
<div class="banner">{_esc(data.get("honesty"))}</div>
<p class="muted">generated {_esc(data.get("generated_utc"))} ·
<span class="pill">ready=false</span>
<span class="pill {'ok' if data.get('ok') else 'bad'}">ok={_esc(data.get("ok"))}</span>
<span class="pill">residual={_esc(data.get("residual_count"))}</span></p>
<p>session {_esc(data.get("session_id"))}<br/>
<code class="muted">{_esc(data.get("path"))}</code></p>
<p>chain_ok={_esc(chain.get("ok"))} · events={_esc(chain.get("events"))} ·
tip=<code>{_esc(str(chain.get("tip_hash") or "")[:24])}…</code><br/>
seal_sha256=<code>{_esc(str(data.get("seal_sha256") or "")[:24])}…</code></p>
<h2>mismatches</h2>
<table>
<thead><tr><th>asset</th><th>detail</th></tr></thead>
<tbody>
{mm_rows or "<tr><td colspan='2' class='muted'>(none)</td></tr>"}
</tbody>
</table>
</body></html>
"""


def write_verify(
    journal: SessionJournal,
    dest: Path,
    *,
    fmt: str = "json",
) -> dict[str, Any]:
    """Run verify and write JSON or HTML beside the session."""
    data = verify_session(journal)
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        dest.write_text(render_verify_html(data), encoding="utf-8")
    else:
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    data["written"] = str(dest)
    data["format"] = fmt
    return data
