"""Glama TDQS enrichment for BlackBox MCP tools/list definitions.

Targets TDQS 1.2 axes (purpose, when/when-not siblings, behavior, param semantics,
annotations). Does not invent PASS/soak. Tool count stays intentional — disambiguation
is fixed in prose, not by silent catalog merge.
"""

from __future__ import annotations

from typing import Any

MIN_DESC_LEN = 140

# Common parameter prose (applied when a property lacks description).
PROP_DESCRIPTIONS: dict[str, str] = {
    "html": "When true, also write an HTML inspection report next to JSON (inspection only).",
    "out": "Optional absolute/relative path for the primary export file; defaults under the session dir.",
    "deep": "When true, include deeper aggregates (more scans; still not PASS).",
    "limit": "Max rows to return (positive int); omitted uses tool default.",
    "kind": (
        "Event kind string: filter (exact/glob per tool) or raw kind for blackbox_event "
        "(e.g. operator.note, capture.gap)."
    ),
    "pack_out": "Optional path for the .bbpack.zip when pack=true.",
    "skip_proofpack": "When true with seal, skip soft ProofPack sibling dry-run.",
    "dry_run": "When true, plan/preview only — no sibling seal write.",
    "text": "Free-text body; PASS/soak/authentic vocabulary is refused where noted.",
    "tag": "Optional short operator tag for notes (annotation only).",
    "reason": "Human-readable reason string for close/gap (observation, not a grade).",
    "note": "Optional extra note string attached to the gap/event.",
    "label": "Optional session label for init (inventory metadata only).",
    "agent": "Optional agent id string for init (inventory metadata only).",
    "call_id": "Tool-call correlation id used to pair call/result events.",
    "query": "Non-empty substring to search (kind+payload); empty refused.",
    "case_sensitive": "When true, substring match is case-sensitive (default false).",
    "mode": "Index mode: upsert (default) or rebuild (full rescan).",
    "tool": "Filter by recorded tool name (query/index surfaces).",
    "session_id": "Optional session id filter when querying the SQLite index.",
    "other_session": "Filesystem path to another session directory for ReplayDiff.",
    "cassette": "Path to cassette.json for import (HTML refused).",
    "dest": "Parent directory for imported/unpacked session (default: sessions root).",
    "pack": "Path to a .bbpack.zip for list/verify/unpack.",
    "profile": "Soft policy base: default|strict|off (never hard ban).",
    "policy_file": "Path to dup.blackbox.policy/1 YAML/JSON (optional).",
    "rate_limit": "Override max calls in window (-1 keeps file/profile).",
    "rate_window": "Override rate window seconds when supported.",
    "deny_tools": "Extra soft-deny tool-name patterns (union with file).",
    "confirm": "Prune apply flag — MCP always refuses delete; dry-run only.",
    "include_sealed": "When true, include sealed sessions in prune plan listing.",
    "status": "Optional sessions filter (e.g. sealed/open) for inventory list.",
    "since_seq": "Only events with seq greater than this integer.",
    "max_events": "Cap events returned by a finite watch snapshot.",
    "phase": "tool phase: call or result.",
    "name": "Recorded MCP tool name string.",
    "arguments": "Call-phase arguments object/JSON (redacted before digests).",
    "result": "Result-phase object/JSON (redacted before digests).",
    "is_error": "When true, mark mcp.tools.result as is_error.",
    "payload": "JSON object payload for raw event append (default {}).",
    "digest_of": "Optional nested value hashed into payload.digest.",
    "paths": "Optional list of paths for honesty lint (files/dirs).",
    "older_than_days": "Prune plan age threshold in days (dry-run inventory).",
}

# name -> (title, description, readOnly, destructive, idempotent, openWorld)
# Descriptions MUST name siblings for the overlapping inventory cluster.
TOOL_SPECS: dict[str, tuple[str, str, bool, bool, bool, bool]] = {
    "blackbox_doctor": (
        "Doctor inventory",
        "Run BlackBox doctor inventory for the process/sessions root: chain health, "
        "tool catalog presence, optional deep aggregates. Use when diagnosing the "
        "recorder itself. When-not: use blackbox_health for cheap liveness only; "
        "blackbox_readiness for always-false mission gaps; blackbox_manifest for one "
        "session file inventory; blackbox_report for operator narrative. deep=true "
        "scans more; html/out write inspection files. Doctor ok ≠ PASS / ≠ soak.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_health": (
        "Health liveness",
        "Return process liveness plus shallow session/tool counts. Use for a quick "
        "alive check before deeper work. When-not: blackbox_doctor --deep for "
        "inventory; blackbox_readiness for human-review gaps; blackbox_verify for "
        "digest integrity. Optional html/out. Health ≠ doctor / ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_holes": (
        "Hole map",
        "Build the hole map for the active recording session: what the journal still "
        "cannot prove. Use after recording/seal to list residual gaps. When-not: "
        "blackbox_gaps lists capture.gap events only; blackbox_readiness lists "
        "always-false readiness reasons; blackbox_report is narrative summary. "
        "Optional html/out. Hole map ≠ PASS / ≠ authentic.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_readiness": (
        "Readiness (always false)",
        "Return readiness for the active session — machine ready is always false and "
        "lists human-review gaps. Use to refuse green theatre. When-not: "
        "blackbox_verify for digest match; blackbox_holes for residual attack surface; "
        "blackbox_doctor for process inventory. Optional html/out. Never claims PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_claim": (
        "Assert claim",
        "Append claim.assert text to the active session. Refuses PASS/soak/authentic "
        "vocabulary at the boundary. Use to record operator speech about observed "
        "bytes. When-not: blackbox_note for tagged annotations; blackbox_claims to "
        "list prior claims; blackbox_event for raw kinds. Claim ≠ verification.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_claims": (
        "List claims",
        "List/export claim.assert events (optional limit/html/out). Use to inventory "
        "operator speech. When-not: blackbox_claim to append; blackbox_notes for "
        "operator.note; blackbox_summary for shallow counts. Inventory ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_init": (
        "Init sibling session",
        "Create a new recording session under the sessions root (label/agent optional). "
        "Does not switch the active MCP recorder process. Use to open a sibling journal. "
        "When-not: blackbox_close/seal on the active session; blackbox_cassette_import "
        "to restore from cassette. Init ≠ PASS / ≠ auto-switch.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_seal": (
        "Seal digests",
        "Seal digests for the active session (writes seal artifacts; optional pack zip; "
        "optional skip_proofpack). Use when finishing observation and needing verify. "
        "When-not: blackbox_close without seal; blackbox_verify after seal; "
        "blackbox_pack only after seal+verify; blackbox_proofpack for soft sibling. "
        "Seal ≠ PASS / ≠ readiness.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_close": (
        "Close session",
        "Append session.close on the active session. Optional seal=true (and pack / "
        "skip_proofpack with seal). Use to mark the journal closed. When-not: "
        "blackbox_seal alone if already closed; blackbox_init for a new sibling. "
        "Close/seal ≠ PASS. pack without seal is refused by semantics.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_summary": (
        "Summary counts",
        "Shallow session inventory counts (events/notes/gaps/claims + seal presence). "
        "Use for a one-screen census. When-not: blackbox_report for narrative; "
        "blackbox_kinds for histogram; blackbox_manifest for file/chain inventory; "
        "blackbox_exports for on-disk export index. Optional html/out. ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_kinds": (
        "Kind histogram",
        "Event-kind histogram for the active session (optional limit/html/out). Use to "
        "see which kinds dominate. When-not: blackbox_timeline for ordered events; "
        "blackbox_summary for totals; blackbox_invoked for tool-name histogram. "
        "Inventory only — not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_recent": (
        "Recent events",
        "Last N journal events (optional kind/limit/html/out). Use for a short tail "
        "window. When-not: blackbox_timeline for filtered ordered export; "
        "blackbox_watch for finite backlog snapshot; blackbox_search for substring. "
        "Observation window — not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_pairs": (
        "Call/result pairs",
        "Inventory mcp.tools.call/result pairs by call_id (optional html/out). "
        "Unmatched/orphan rows flag capture gaps. When-not: blackbox_find for one "
        "call_id; blackbox_dupes for reused ids; blackbox_latency for deltas; "
        "blackbox_failures for is_error. Not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_failures": (
        "Failures inventory",
        "Inventory tool is_error results and *.error kinds (optional limit/html/out). "
        "Use to list observed faults. When-not: blackbox_pairs for pairing; "
        "blackbox_holes for residual unprovables; blackbox_doctor for process health. "
        "Observation of faults — not a grade / not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_invoked": (
        "Invoked tools histogram",
        "Histogram of observed mcp.tools.* names (optional limit/html/out). Use to see "
        "what was called. When-not: blackbox_tools for the stub catalog; "
        "blackbox_query for indexed rows; blackbox_kinds for event kinds. Not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_tags": (
        "Note tags histogram",
        "Histogram of operator.note tags (optional limit/html/out). Use for annotation "
        "taxonomy. When-not: blackbox_notes to list notes; blackbox_note to append; "
        "blackbox_claims for claim.assert. Annotation inventory — not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_span": (
        "Event time span",
        "First→last event wall-clock span (optional html/out). Use for duration "
        "inventory of the journal. When-not: blackbox_latency for call→result deltas; "
        "blackbox_watch for live-ish snapshots. Observation only — not soak / not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_find": (
        "Find by call_id",
        "Lookup journal events by call_id and report pair_status (optional html/out). "
        "Requires call_id. When-not: blackbox_pairs for full pair table; "
        "blackbox_search for substring; blackbox_query for index filters. Not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_dupes": (
        "Duplicate call_ids",
        "List reused call_ids (optional limit/html/out). Use to spot capture anomalies. "
        "When-not: blackbox_pairs for unmatched/orphan; blackbox_find for one id. "
        "Capture anomaly inventory — not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_latency": (
        "Call→result latency",
        "Call→result wall-clock deltas for paired call_ids (optional limit/html/out). "
        "Use for timing inventory. When-not: blackbox_span for whole-session span; "
        "blackbox_pairs for pairing without timing. Not soak / not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_search": (
        "Search kind+payload",
        "Substring search over kind + payload JSON (requires non-empty query; optional "
        "kind/limit/case_sensitive/html/out). When-not: blackbox_query for indexed "
        "filters; blackbox_find for call_id; blackbox_timeline for ordered listing. "
        "Empty query refused. On-demand — not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_exports": (
        "Exports index",
        "Scan on-disk inspection exports and write exports_index (no reseal). Optional "
        "html/out. When-not: blackbox_manifest for session files; blackbox_seal to "
        "create exports; blackbox_pack for zip. Exports index ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_verify": (
        "Verify seal digests",
        "Verify seal + chain digests for the active session. ok=true means digests "
        "matched at verify time — not readiness. When-not: blackbox_pack_verify for "
        "offline zip digests; blackbox_pack_list for manifest inventory without check; "
        "blackbox_readiness for always-false gaps. Optional html/out.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_gap": (
        "Record capture.gap",
        "Append capture.gap for an unobserved interval (reason required). Contradicts "
        "continuity by design. When-not: blackbox_gaps to list gaps; blackbox_holes "
        "for residual map; blackbox_event for other kinds. Never PASS.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_gaps": (
        "List capture.gaps",
        "List/export capture.gap events (optional limit/html/out). When-not: "
        "blackbox_gap to append; blackbox_holes for broader hole map; "
        "blackbox_failures for tool errors. Continuity contradicted — not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_event": (
        "Append raw event",
        "Append a raw journal event (kind required; optional payload/digest_of) on the "
        "active session. When-not: blackbox_tool for mcp.tools call/result; "
        "blackbox_note/claim/gap for typed operator events. Observation only — never PASS.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_tool": (
        "Record tool call/result",
        "Record mcp.tools.call or mcp.tools.result with redacted digests (phase+name "
        "required). When-not: blackbox_event for arbitrary kinds; blackbox_pairs to "
        "inspect pairing afterward. Tool record ≠ PASS.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_index": (
        "SQLite index upsert",
        "Upsert the active session into the SQLite query index (mode=upsert|rebuild). "
        "Index ≠ seal. When-not: blackbox_query to read the index; blackbox_seal for "
        "digests; blackbox_sessions for filesystem inventory. Optional html/out.",
        False,
        False,
        True,
        False,
    ),
    "blackbox_query": (
        "Query index",
        "Query indexed events by kind/tool/call_id/session_id (optional limit/html/out). "
        "Re-verify JSONL for integrity when applicable. When-not: blackbox_search for "
        "raw substring; blackbox_timeline for ordered journal; blackbox_index to refresh. "
        "Query ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_report": (
        "Operator report",
        "Build a narrative operator summary for the active session (counts, holes "
        "pointers, optional html/out write). Use when a human needs a single "
        "readable brief after recording. When-not: blackbox_summary for compact "
        "census counts only; blackbox_manifest for files/chain inventory; "
        "blackbox_holes for residual hole map; blackbox_readiness for always-false "
        "mission gaps; blackbox_cassette for exportable replay. Report ≠ PASS / "
        "≠ readiness / ≠ seal verify.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_cassette": (
        "Export cassette",
        "Export an inspection cassette for the active session. JSON is importable; "
        "HTML is inspection-only. When-not: blackbox_cassette_import to restore; "
        "blackbox_pack for sealed zip; blackbox_timeline for event listing. "
        "Cassette ≠ PASS / ≠ live replay.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_cassette_import": (
        "Import cassette",
        "Import cassette.json into a new session dir (default sessions root). HTML "
        "refused. When-not: blackbox_cassette to export; blackbox_unpack for .bbpack; "
        "blackbox_init for empty sibling. Import ≠ live replay / ≠ PASS.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_diff": (
        "ReplayDiff sessions",
        "Structural ReplayDiff vs another session path (other_session required). "
        "identical ≠ PASS. When-not: blackbox_verify for digests; blackbox_timeline "
        "for one session. Optional html/out.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_pack": (
        "Pack sealed session",
        "Zip the sealed active session into .bbpack.zip for offline inspection. "
        "Requires prior seal+verify. When-not: blackbox_seal with pack=true; "
        "blackbox_pack_verify to check digests; blackbox_pack_list to list without "
        "verify; blackbox_unpack to extract. Pack ≠ PASS.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_policy": (
        "Resolve soft policy",
        "Resolve soft MCP policy for this process: profile (default|strict|off) "
        "and/or dup.blackbox.policy/1 file, optional rate_limit/rate_window/"
        "deny_tools overlays. Returns the effective soft-refuse plan — inspection "
        "only, never hard ban / never mutates the journal. Use before long runs to "
        "confirm deny patterns. When-not: blackbox_lint for PASS/soak vocabulary; "
        "blackbox_doctor for process inventory; runtime --policy/--deny-tool on the "
        "shim for process start flags. Optional html/out. Policy ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_manifest": (
        "Session manifest",
        "Compact inventory of the active session (files/chain/seal presence). "
        "When-not: blackbox_exports for post-seal export index; blackbox_report for "
        "narrative; blackbox_doctor for process-wide inventory. Optional html/out. "
        "Inventory ≠ PASS / ≠ authentic.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_pack_verify": (
        "Verify pack digests",
        "Verify a .bbpack.zip against pack_manifest digests (no unpack). ok=true means "
        "listed digests matched — not PASS. When-not: blackbox_pack_list for inventory "
        "without digests; blackbox_verify for live session seal; blackbox_unpack to "
        "extract. Optional html/out.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_pack_list": (
        "List pack inventory",
        "List pack_manifest inventory for a .bbpack.zip (no digest check). ok=true "
        "means readable manifest — not verify. When-not: blackbox_pack_verify for "
        "integrity; blackbox_unpack to extract. Optional html/out. Listing ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_unpack": (
        "Unpack bbpack",
        "Extract a .bbpack.zip into a new session dir under dest (default sessions "
        "root). Inspection only. When-not: blackbox_cassette_import for cassette.json; "
        "blackbox_pack_verify before trust. Not live replay / not PASS.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_note": (
        "Append operator.note",
        "Append operator.note to the active session (text required; optional tag). "
        "Refuses PASS/soak/authentic vocabulary. When-not: blackbox_claim for "
        "claim.assert; blackbox_notes to list; blackbox_event for raw kinds. "
        "Annotation ≠ PASS.",
        False,
        False,
        False,
        False,
    ),
    "blackbox_notes": (
        "List operator.notes",
        "List/export operator.note events from the active session (optional tag "
        "filter, limit, html/out). Read-only annotation inventory — does not append. "
        "Use to review what operators already wrote. When-not: blackbox_note to "
        "append a new note; blackbox_tags for tag histogram only; blackbox_claims "
        "for claim.assert speech; blackbox_recent for mixed last-N events. "
        "Notes list ≠ PASS / ≠ verification.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_sessions": (
        "List sessions",
        "List/export local sessions under the sessions root (optional deep/status/"
        "limit/html/out). When-not: blackbox_timeline for one session's events; "
        "blackbox_doctor for process inventory; blackbox_init to create. "
        "Inventory only — not PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_timeline": (
        "Session timeline",
        "List/export active-session events (kind/limit/since_seq; optional html/out). "
        "When-not: blackbox_recent for last-N only; blackbox_watch for finite "
        "backlog snapshot; blackbox_search for substring. Timeline ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_lint": (
        "Honesty vocabulary lint",
        "Honesty vocabulary lint (bans PASS/soak theatre) over text and/or paths. "
        "ok=true means no banned phrases — not product PASS. When-not: "
        "blackbox_claim/note which refuse at append; blackbox_redact for secret "
        "preview. Optional html/out.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_tools": (
        "List stub catalog",
        "List/export the stable BlackBox MCP stub tool catalog "
        "(dup.blackbox.tools/1) — the declared tool surface, not what was called. "
        "Optional html/out write. Use when documenting or diffing the stub API. "
        "When-not: blackbox_invoked for observed mcp.tools.* name histogram from "
        "the journal; blackbox_doctor for process/sessions inventory; "
        "blackbox_kinds for event-kind histogram. Catalog listing ≠ PASS / "
        "≠ observed traffic.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_prune": (
        "Prune plan (dry-run)",
        "Dry-run prune plan for the sessions root (dup.blackbox.prune/1). MCP never "
        "deletes — confirm/apply refused. When-not: filesystem ops outside MCP; "
        "blackbox_sessions to list. Optional html/out. Prune ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_watch": (
        "Finite watch snapshot",
        "Finite watch snapshot of the active session (--once backlog). Optional "
        "kind/since_seq/max_events; optional html/out. Live infinite tail not "
        "supported over MCP. When-not: blackbox_timeline for full filtered list; "
        "blackbox_recent for last-N. Watch ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "blackbox_proofpack": (
        "Soft ProofPack sibling",
        "Optional sibling ProofPack seal of events.jsonl (requires blackbox seal + "
        "proofpack on PATH). Soft refuse if missing. Optional dry_run; optional "
        "html/out. When-not: blackbox_seal/verify for BlackBox digests; never merges "
        "MCP catalogs. Sibling ≠ PASS.",
        False,
        False,
        False,
        True,
    ),
    "blackbox_redact": (
        "Redact preview",
        "Preview secret-key redaction and digest for a JSON payload or text without "
        "storing the original secrets. Provide payload (object) or text (JSON string); "
        "optional html/out write. Use to check redaction before committing trails. "
        "When-not: blackbox_tool (records a redacted call/result); blackbox_lint for "
        "PASS/soak vocabulary bans; blackbox_policy for soft deny/rate plans. "
        "Preview ≠ PASS / ≠ persisted redact log of secrets.",
        True,
        False,
        True,
        False,
    ),
}

# Sibling names that must appear in descriptions for hygiene gate.
SIBLING_ROUTING: dict[str, tuple[str, ...]] = {
    "blackbox_doctor": ("blackbox_health", "blackbox_readiness", "blackbox_manifest"),
    "blackbox_health": ("blackbox_doctor", "blackbox_readiness"),
    "blackbox_holes": ("blackbox_gaps", "blackbox_readiness", "blackbox_report"),
    "blackbox_readiness": ("blackbox_verify", "blackbox_holes", "blackbox_doctor"),
    "blackbox_verify": ("blackbox_pack_verify", "blackbox_pack_list", "blackbox_readiness"),
    "blackbox_pack_verify": ("blackbox_pack_list", "blackbox_verify", "blackbox_unpack"),
    "blackbox_pack_list": ("blackbox_pack_verify", "blackbox_unpack"),
    "blackbox_pack": ("blackbox_seal", "blackbox_pack_verify", "blackbox_pack_list"),
    "blackbox_seal": ("blackbox_close", "blackbox_verify", "blackbox_pack"),
    "blackbox_close": ("blackbox_seal", "blackbox_init"),
    "blackbox_summary": ("blackbox_report", "blackbox_kinds", "blackbox_manifest"),
    "blackbox_report": (
        "blackbox_summary",
        "blackbox_manifest",
        "blackbox_holes",
        "blackbox_readiness",
        "blackbox_cassette",
    ),
    "blackbox_manifest": ("blackbox_exports", "blackbox_report", "blackbox_doctor"),
    "blackbox_timeline": ("blackbox_recent", "blackbox_watch", "blackbox_search"),
    "blackbox_recent": ("blackbox_timeline", "blackbox_watch"),
    "blackbox_watch": ("blackbox_timeline", "blackbox_recent"),
    "blackbox_query": ("blackbox_search", "blackbox_timeline", "blackbox_index"),
    "blackbox_search": ("blackbox_query", "blackbox_find", "blackbox_timeline"),
    "blackbox_find": ("blackbox_pairs", "blackbox_search"),
    "blackbox_pairs": ("blackbox_find", "blackbox_dupes", "blackbox_latency"),
    "blackbox_tools": ("blackbox_invoked", "blackbox_doctor", "blackbox_kinds"),
    "blackbox_invoked": ("blackbox_tools", "blackbox_query"),
    "blackbox_claim": ("blackbox_note", "blackbox_claims"),
    "blackbox_note": ("blackbox_claim", "blackbox_notes"),
    "blackbox_notes": ("blackbox_note", "blackbox_tags", "blackbox_claims", "blackbox_recent"),
    "blackbox_policy": ("blackbox_lint", "blackbox_doctor"),
    "blackbox_redact": ("blackbox_tool", "blackbox_lint", "blackbox_policy"),
    "blackbox_gap": ("blackbox_gaps", "blackbox_holes"),
    "blackbox_gaps": ("blackbox_gap", "blackbox_holes"),
    "blackbox_cassette": ("blackbox_cassette_import", "blackbox_pack"),
    "blackbox_cassette_import": ("blackbox_cassette", "blackbox_unpack"),
    "blackbox_sessions": ("blackbox_timeline", "blackbox_doctor", "blackbox_init"),
}


def enrich_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return a new tools/list payload with TDQS-oriented descriptions/annotations/params."""
    out: list[dict[str, Any]] = []
    for raw in tools:
        tool = dict(raw)
        name = str(tool.get("name") or "")
        spec = TOOL_SPECS.get(name)
        if spec:
            title, desc, read_only, destructive, idempotent, open_world = spec
            tool["description"] = desc
            tool["annotations"] = {
                "title": title,
                "readOnlyHint": read_only,
                "destructiveHint": destructive,
                "idempotentHint": idempotent,
                "openWorldHint": open_world,
            }
        else:
            # Fail closed for unknown tools: keep description but require annotations.
            desc = str(tool.get("description") or "").strip()
            tool["annotations"] = {
                "title": name.replace("blackbox_", "").replace("_", " ").title() or name,
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            }
            if len(desc) < MIN_DESC_LEN:
                tool["description"] = (
                    f"{desc} Use for BlackBox journal/MCP surfaces on the active session. "
                    "When-not: prefer a more specific blackbox_* sibling. Observation ≠ PASS."
                ).strip()

        schema = dict(tool.get("inputSchema") or {"type": "object", "properties": {}})
        props = dict(schema.get("properties") or {})
        for prop_name, prop_schema in list(props.items()):
            if not isinstance(prop_schema, dict):
                continue
            enriched = dict(prop_schema)
            if not str(enriched.get("description") or "").strip():
                ptype = enriched.get("type")
                if prop_name == "pack" and ptype == "boolean":
                    enriched["description"] = (
                        "When true with seal/close, also write a .bbpack.zip after seal."
                    )
                elif prop_name == "pack" and ptype == "string":
                    enriched["description"] = "Path to a .bbpack.zip for list/verify/unpack."
                else:
                    shared = PROP_DESCRIPTIONS.get(prop_name)
                    if shared:
                        enriched["description"] = shared
                    else:
                        enriched["description"] = f"Parameter `{prop_name}` for {name}."
            # Ensure type exists when missing (event.payload etc.).
            if "type" not in enriched and prop_name in {"payload", "arguments", "result"}:
                enriched["type"] = "object"
            props[prop_name] = enriched
        schema["properties"] = props
        schema["additionalProperties"] = False
        if "type" not in schema:
            schema["type"] = "object"
        tool["inputSchema"] = schema
        out.append(tool)
    return out


def hygiene_errors(tools: list[dict[str, Any]]) -> list[str]:
    """Return TDQS hygiene failures (empty = pass)."""
    errors: list[str] = []
    names = {str(t.get("name") or "") for t in tools}
    for t in tools:
        name = str(t.get("name") or "")
        desc = str(t.get("description") or "").strip()
        ann = t.get("annotations") if isinstance(t.get("annotations"), dict) else {}
        title = str(ann.get("title") or "").strip()
        if not desc:
            errors.append(f"{name}: empty description")
            continue
        if desc.lower() == name.lower() or (title and desc.lower() == title.lower()):
            errors.append(f"{name}: tautological description")
        if len(desc) < MIN_DESC_LEN:
            errors.append(f"{name}: description length {len(desc)} < {MIN_DESC_LEN}")
        for hint in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"):
            if not isinstance(ann.get(hint), bool):
                errors.append(f"{name}: annotations.{hint} must be bool")
        if not title:
            errors.append(f"{name}: missing annotations.title")
        schema = t.get("inputSchema") or {}
        if schema.get("additionalProperties") is not False:
            errors.append(f"{name}: additionalProperties must be False")
        for prop_name, prop_schema in (schema.get("properties") or {}).items():
            if not isinstance(prop_schema, dict):
                errors.append(f"{name}.{prop_name}: property schema must be object")
                continue
            if not str(prop_schema.get("description") or "").strip():
                errors.append(f"{name}.{prop_name}: missing description")
        for sib in SIBLING_ROUTING.get(name, ()):
            if sib not in names:
                errors.append(f"{name}: sibling {sib} missing from tools/list")
            elif sib not in desc:
                errors.append(f"{name}: description must name sibling {sib!r}")
        if name not in TOOL_SPECS:
            errors.append(f"{name}: missing TOOL_SPECS entry")
    missing_specs = sorted(set(TOOL_SPECS) - names)
    for name in missing_specs:
        errors.append(f"{name}: TOOL_SPECS entry unused (tool missing)")
    return errors
