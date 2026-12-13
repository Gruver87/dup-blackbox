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
        "Doctor process inventory",
        'Run BlackBox doctor inventory across the sessions root and recorder chain: tool-catalog presence, chain health, optional deep aggregates; returns {ok,...} plus optional html/out inspection files. Call when the MCP shim or roots look wrong. Not cheap liveness (use blackbox_health). Not always-false mission gaps (use blackbox_readiness). Not one-session file census (use blackbox_manifest). deep=true scans more; doctor ok ≠ PASS / ≠ soak.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_health": (
        "Health liveness probe",
        'Return process liveness with shallow session and tool counts as {ok,...} for a fast alive check before deeper work. Not full doctor inventory (use blackbox_doctor; deep=true for aggregates). Not human-review readiness refusal (use blackbox_readiness; machine ready stays false). Optional html/out. Health ok ≠ doctor / ≠ PASS / ≠ soak.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_holes": (
        "Session hole map",
        'Build the residual hole map for the active recording session — what journal bytes still cannot prove; returns {ok,...}. Use after recording or seal. Not capture.gap-only list (use blackbox_gaps). Not always-false readiness reasons (use blackbox_readiness). Not operator narrative brief (use blackbox_report). Optional html/out. Hole map ≠ PASS / ≠ authentic.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_readiness": (
        "Readiness (always false)",
        'Return readiness for the active session where machine ready is always false and human-review gaps are listed; {ok,...} refuses green theatre. Not digest integrity (use blackbox_verify; ok=true is digests only). Not residual attack surface map (use blackbox_holes). Not process inventory (use blackbox_doctor). Optional html/out. Never claims PASS or soak.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_claim": (
        "Append claim.assert",
        'Append claim.assert text to the active session journal; boundary refuses PASS/soak/authentic vocabulary; returns {ok,...}. Use to record operator speech about observed bytes. Not tagged annotations (use blackbox_note). Not listing prior claims (use blackbox_claims). Not arbitrary event kinds (use blackbox_event). Claim text ≠ verification.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_claims": (
        "List claim.assert",
        'List and export claim.assert events from the active session (optional limit/html/out); read-only {ok,...} inventory of operator speech. Not appending claims (use blackbox_claim). Not operator.note stream (use blackbox_notes). Not shallow census totals (use blackbox_summary). Listing ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_init": (
        "Init sibling session",
        'Create a new sibling recording session under the sessions root (label/agent optional metadata); returns {ok,...} with session path. Does not switch the active MCP recorder process. Not closing/sealing the active journal (use blackbox_close / blackbox_seal). Not restoring from cassette (use blackbox_cassette_import). Init ≠ PASS / ≠ auto-switch.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_seal": (
        "Seal session digests",
        'Seal digest artifacts for the active session (optional pack zip, skip_proofpack); writes seal files; returns {ok,...}. Call when finishing observation before verify/pack. Not close-only without seal intent (use blackbox_close). Not digest check alone (use blackbox_verify after seal). Not offline zip without live seal (use blackbox_pack after seal+verify). Seal ≠ PASS / ≠ readiness.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_close": (
        "Close active session",
        'Append session.close on the active journal; optional seal=true with pack / skip_proofpack; returns {ok,...}. Use to mark the session closed. Not seal-only on an already-closed flow (use blackbox_seal). Not opening a blank sibling (use blackbox_init). Close/seal ≠ PASS. pack without seal refused by semantics.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_summary": (
        "Session summary counts",
        'Return shallow session census counts (events, notes, gaps, claims, seal presence) as {ok,...}; optional html/out. One-screen inventory. Not narrative operator brief (use blackbox_report). Not event-kind histogram (use blackbox_kinds). Not files/chain manifest (use blackbox_manifest). Census ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_kinds": (
        "Event-kind histogram",
        'Return event-kind histogram for the active session (optional limit/html/out) as {ok,...}. Use to see which kinds dominate. Not ordered timeline export (use blackbox_timeline). Not totals-only census (use blackbox_summary). Not mcp.tools name histogram (use blackbox_invoked). Inventory only — not PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_recent": (
        "Recent journal events",
        'Return the last N journal events for the active session (optional kind/limit/html/out) as {ok,...}. Short tail window for quick scan. Not full filtered ordered export (use blackbox_timeline). Not finite backlog snapshot with since_seq (use blackbox_watch). Observation window — not PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_pairs": (
        "MCP call/result pairs",
        'Inventory mcp.tools.call/result pairs by call_id (optional html/out); {ok,...} flags unmatched/orphan rows as capture gaps. Not single call_id lookup (use blackbox_find). Not reused-id anomaly list (use blackbox_dupes). Not call-to-result timing deltas (use blackbox_latency). Pair table ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_failures": (
        "Tool failures inventory",
        'Inventory tool is_error results and *.error event kinds (optional limit/html/out); returns {ok,...} listing observed faults. Not pairing health (use blackbox_pairs). Not residual unprovables map (use blackbox_holes). Not process/shim health (use blackbox_doctor). Fault inventory — not a grade / not PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_invoked": (
        "Invoked tools histogram",
        'Return histogram of observed mcp.tools.* names from the journal (optional limit/html/out) as {ok,...}. Use to see what was actually called. Not stub catalog declaration (use blackbox_tools). Not SQLite index filters (use blackbox_query). Not event-kind histogram (use blackbox_kinds). Observed traffic ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_tags": (
        "Note tags histogram",
        'Return histogram of operator.note tags (optional limit/html/out) as {ok,...} for annotation taxonomy. Not listing note bodies (use blackbox_notes). Not appending notes (use blackbox_note). Not claim.assert speech (use blackbox_claims). Tag census — not PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_span": (
        "Journal time span",
        'Return first-to-last event wall-clock span for the active session (optional html/out) as {ok,...}. Duration inventory of the journal. Not per-call mcp.tools latency (use blackbox_latency). Not finite live-ish snapshot (use blackbox_watch). Observation only — not soak / not PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_find": (
        "Find by call_id",
        'Lookup journal events by call_id and report pair_status (call_id required; optional html/out); returns {ok,...}. Not full pair table (use blackbox_pairs). Not substring over kind+payload (use blackbox_search). Not indexed SQLite filters (use blackbox_query). Lookup ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_dupes": (
        "Duplicate call_ids",
        'List reused call_ids in the active session (optional limit/html/out) as {ok,...}; capture anomaly inventory. Not unmatched/orphan pairing rows (use blackbox_pairs). Not single-id lookup (use blackbox_find). Duplicates list ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_latency": (
        "Call-to-result latency",
        'Return call-to-result wall-clock deltas for paired call_ids (optional limit/html/out) as {ok,...}. Timing inventory for mcp.tools pairs. Not whole-session first-to-last span (use blackbox_span). Not pairing without timing (use blackbox_pairs). Latency report ≠ soak / ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_search": (
        "Search kind and payload",
        'Substring-search kind plus payload JSON on the active journal (query required non-empty; optional kind/limit/case_sensitive/html/out); returns {ok,...}. Empty query refused. Not SQLite index filters (use blackbox_query). Not call_id lookup (use blackbox_find). Not ordered listing (use blackbox_timeline). On-demand search ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_exports": (
        "Exports on-disk index",
        'Scan on-disk inspection exports for the active session and write exports_index (no reseal); returns {ok,...}. Optional html/out. Not session files/chain manifest (use blackbox_manifest). Not creating seal exports (use blackbox_seal). Not offline zip (use blackbox_pack). Exports index ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_verify": (
        "Verify seal digests",
        'Verify seal and chain digests for the active session; {ok,...} with ok=true means digests matched at verify time — not readiness. Not offline .bbpack digest check (use blackbox_pack_verify). Not manifest listing without digests (use blackbox_pack_list). Not always-false mission gaps (use blackbox_readiness). Optional html/out.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_gap": (
        "Record capture.gap",
        'Append capture.gap for an unobserved interval (reason required) on the active session; returns {ok,...}; contradicts continuity by design. Not listing gaps (use blackbox_gaps). Not broader residual hole map (use blackbox_holes). Not other event kinds (use blackbox_event). Never PASS.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_gaps": (
        "List capture.gaps",
        'List and export capture.gap events (optional limit/html/out) as {ok,...}. Continuity contradictions on record. Not appending a gap (use blackbox_gap). Not full hole map (use blackbox_holes). Not tool is_error inventory (use blackbox_failures). Gap list ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_event": (
        "Append raw event",
        'Append a raw journal event on the active session (kind required; optional payload/digest_of); returns {ok,...}. Not structured mcp.tools call/result (use blackbox_tool). Not typed operator.note (use blackbox_note). Not claim.assert or capture.gap helpers (use blackbox_claim / blackbox_gap). Observation append — never PASS.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_tool": (
        "Record MCP tool phase",
        'Record mcp.tools.call or mcp.tools.result with redacted digests (phase and name required); returns {ok,...}. Not arbitrary kinds (use blackbox_event). Not post-hoc pair inspection (use blackbox_pairs after recording). Tool record ≠ PASS.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_index": (
        "SQLite index upsert",
        'Upsert or rebuild the SQLite query index for the active session (mode=upsert|rebuild); returns {ok,...}; index ≠ seal. Not reading the index (use blackbox_query). Not digest seal (use blackbox_seal). Not filesystem session list (use blackbox_sessions). Optional html/out.',
        False,
        False,
        True,
        False,
    ),
    "blackbox_query": (
        "Query SQLite index",
        'Query indexed events by kind/tool/call_id/session_id (optional limit/html/out); returns {ok,...}; re-verifies JSONL when applicable. Not raw substring journal search (use blackbox_search). Not ordered JSONL export (use blackbox_timeline). Not refreshing index (use blackbox_index). Query ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_report": (
        "Operator narrative report",
        'Build a narrative operator summary for the active session (counts, hole pointers; optional html/out); returns {ok,...}. Use when a human needs one readable brief. Not compact census only (use blackbox_summary). Not files/chain manifest (use blackbox_manifest). Not residual hole map detail (use blackbox_holes). Not always-false readiness (use blackbox_readiness). Not exportable replay cassette (use blackbox_cassette). Report ≠ PASS / ≠ readiness / ≠ seal verify.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_cassette": (
        "Export inspection cassette",
        'Export an inspection cassette for the active session; JSON importable, HTML inspection-only; returns {ok,...}. Not restoring into a new dir (use blackbox_cassette_import). Not sealed .bbpack zip (use blackbox_pack). Not raw event listing (use blackbox_timeline). Cassette ≠ PASS / ≠ live replay.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_cassette_import": (
        "Import cassette.json",
        'Import cassette.json into a new session directory (dest defaults to sessions root); HTML refused; returns {ok,...}. Not exporting cassette (use blackbox_cassette). Not extracting .bbpack (use blackbox_unpack). Not empty sibling init (use blackbox_init). Import ≠ live replay / ≠ PASS.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_diff": (
        "ReplayDiff two sessions",
        'Run structural ReplayDiff against another session path (other_session required); returns {ok,...}; identical ≠ PASS. Not digest verify (use blackbox_verify). Not single-session timeline (use blackbox_timeline). Optional html/out.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_pack": (
        "Pack sealed session zip",
        'Zip the sealed active session into .bbpack.zip for offline inspection; requires prior seal+verify; returns {ok,...}. Not inline seal+pack on close (use blackbox_seal with pack=true). Not digest verify of zip (use blackbox_pack_verify). Not manifest-only list (use blackbox_pack_list). Pack ≠ PASS.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_policy": (
        "Resolve soft MCP policy",
        'Resolve soft MCP policy for this process: profile default|strict|off and/or dup.blackbox.policy/1 file plus optional rate/deny overlays; returns {ok,...} effective soft-refuse plan — inspection only, never hard ban, never mutates journal. Not PASS/soak vocabulary lint (use blackbox_lint). Not process inventory (use blackbox_doctor). Optional html/out. Policy ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_manifest": (
        "Session file manifest",
        'Return compact inventory of the active session (files, chain, seal presence) as {ok,...}; optional html/out. Not post-seal exports index (use blackbox_exports). Not narrative brief (use blackbox_report). Not process-wide doctor (use blackbox_doctor). Inventory ≠ PASS / ≠ authentic.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_pack_verify": (
        "Verify pack digests",
        'Verify a .bbpack.zip against pack_manifest digests without unpack; {ok,...} ok=true means listed digests matched — not product PASS. Not manifest-only inventory (use blackbox_pack_list). Not live session seal verify (use blackbox_verify). Not extract (use blackbox_unpack). Optional html/out.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_pack_list": (
        "List pack manifest",
        'List pack_manifest inventory for a .bbpack.zip without digest check; {ok,...} readable manifest — not verify. Not digest integrity (use blackbox_pack_verify). Not extraction (use blackbox_unpack). Optional html/out. Listing ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_unpack": (
        "Unpack .bbpack zip",
        'Extract a .bbpack.zip into a new session dir under dest (default sessions root); returns {ok,...}; inspection only. Not cassette.json import (use blackbox_cassette_import). Not trust without prior verify (call blackbox_pack_verify first). Not live replay / not PASS.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_note": (
        "Append operator.note",
        'Append operator.note to the active session (text required; optional tag); refuses PASS/soak/authentic vocabulary; returns {ok,...}. Not claim.assert (use blackbox_claim). Not listing notes (use blackbox_notes). Not raw kinds (use blackbox_event). Annotation ≠ PASS.',
        False,
        False,
        False,
        False,
    ),
    "blackbox_notes": (
        "List operator.notes",
        'List and export operator.note events from the active session (optional tag filter, limit, html/out); read-only {ok,...}. Not appending (use blackbox_note). Not tag histogram only (use blackbox_tags). Not claim.assert list (use blackbox_claims). Not mixed last-N tail (use blackbox_recent). Notes list ≠ PASS / ≠ verification.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_sessions": (
        "List local sessions",
        'List and export local sessions under the sessions root (optional deep/status/limit/html/out) as {ok,...}. Filesystem inventory. Not one session events (use blackbox_timeline). Not shim doctor (use blackbox_doctor). Not creating sibling (use blackbox_init). Inventory only — not PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_timeline": (
        "Session event timeline",
        'List and export active-session events in order (kind/limit/since_seq; optional html/out); returns {ok,...}. Not last-N-only tail (use blackbox_recent). Not finite watch snapshot (use blackbox_watch). Not substring search (use blackbox_search). Timeline ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_lint": (
        "Honesty vocabulary lint",
        'Run honesty vocabulary lint banning PASS/soak theatre over text and/or paths; {ok,...} ok=true means no banned phrases — not product PASS. Not append-time refusal (use blackbox_claim / blackbox_note). Not secret redaction preview (use blackbox_redact). Optional html/out.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_tools": (
        "List stub tool catalog",
        'List and export the stable BlackBox MCP stub tool catalog (dup.blackbox.tools/1) — declared surface, not observed calls; optional html/out; returns {ok,...}. Use when documenting the stub API. Not observed mcp.tools histogram (use blackbox_invoked). Not process doctor (use blackbox_doctor). Not event-kind histogram (use blackbox_kinds). Catalog ≠ PASS / ≠ observed traffic.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_prune": (
        "Prune plan dry-run",
        'Build dry-run prune plan for the sessions root (dup.blackbox.prune/1); MCP never deletes — confirm apply refused; returns {ok,...}. Not filesystem delete outside MCP. Not session list (use blackbox_sessions). Optional html/out. Prune plan ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_watch": (
        "Finite watch snapshot",
        'Return a finite watch snapshot of the active session (--once backlog; optional kind/since_seq/max_events/html/out) as {ok,...}; infinite live tail unsupported over MCP. Not full filtered timeline (use blackbox_timeline). Not last-N-only (use blackbox_recent). Watch ≠ PASS.',
        True,
        False,
        True,
        False,
    ),
    "blackbox_proofpack": (
        "Soft ProofPack sibling",
        'Optionally run sibling ProofPack seal of events.jsonl (requires BlackBox seal + proofpack on PATH); soft refuse if missing; optional dry_run/html/out; returns {ok,...}. Not BlackBox digests alone (use blackbox_seal / blackbox_verify). Never merges MCP catalogs. Sibling ≠ PASS.',
        False,
        False,
        False,
        True,
    ),
    "blackbox_redact": (
        "Redact preview digest",
        'Preview secret-key redaction and digest for JSON payload or text without storing originals; optional html/out; returns {ok,...}. Use before committing trails. Not recording redacted mcp.tools (use blackbox_tool). Not PASS/soak lint (use blackbox_lint). Not soft deny policy (use blackbox_policy). Preview ≠ PASS / ≠ persisted secrets log.',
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
