"""Minimal MCP stdio shim that records tools/call into a BlackBox session.

Does not merge sibling MCP servers. Proxies JSON-RPC lines to an upstream command
when --upstream is set; otherwise serves the BlackBox MCP tool surface (recorder).

Default --profile core lists 7 happy-path tools; --profile full lists the full catalog.
Handlers for all tools remain; full-only names refuse with isError under core.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any

from dup_blackbox import __version__
from dup_blackbox.errors import BlackBoxError
from dup_blackbox.journal import SessionJournal
from dup_blackbox.policy import RateLimiter, ToolDenyList, resolve_runtime_policy
from dup_blackbox.redact import digest_safe_payload

SERVER_INFO = {"name": "dup-blackbox-mcp", "version": __version__}

# Default agent surface: core (7). Full catalog via --profile full.
# Counts locked by tests/test_mcp_profile.py — do not pad for Glama metrics.
CORE_TOOL_NAMES: frozenset[str] = frozenset(
    {
        "blackbox_init",
        "blackbox_tool",
        "blackbox_close",
        "blackbox_seal",
        "blackbox_holes",
        "blackbox_verify",
        "blackbox_pack",
    }
)

_PROFILE: str = "core"


def _write(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


class Recorder:
    def __init__(self, journal: SessionJournal) -> None:
        self.journal = journal
        self._lock = threading.Lock()

    def event(self, kind: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self.journal.append(kind, payload)


def _stub_tools() -> list[dict[str, Any]]:
    """Full enriched catalog (hygiene / tests / --profile full)."""
    from dup_blackbox.mcp_tdqs import enrich_tools

    return enrich_tools(_stub_tools_raw())


def _stub_tools_full() -> list[dict[str, Any]]:
    """Alias for the full enriched catalog."""
    return _stub_tools()


def _tools_for_session(profile: str | None = None) -> list[dict[str, Any]]:
    """tools/list payload for the active (or given) profile."""
    tools = _stub_tools()
    active = _PROFILE if profile is None else profile
    if active == "full":
        return tools
    return [t for t in tools if t["name"] in CORE_TOOL_NAMES]


def _all_tool_names() -> frozenset[str]:
    return frozenset(t["name"] for t in _stub_tools_raw())


def _active_tool_names(profile: str | None = None) -> frozenset[str]:
    active = _PROFILE if profile is None else profile
    if active == "full":
        return _all_tool_names()
    return CORE_TOOL_NAMES


def _profile_gate_error(name: str, profile: str | None = None) -> dict[str, Any] | None:
    """Refuse hidden tools explicitly (no silent no-op). Unknown names stay unknown."""
    active = _PROFILE if profile is None else profile
    allowed = _active_tool_names(active)
    if name in allowed:
        return None
    all_names = _all_tool_names()
    if name in all_names:
        return {
            "ok": False,
            "error": (
                f"tool '{name}' is available only with --profile full "
                f"(current profile={active}). Restart dup-blackbox-mcp with "
                f"--profile full, or call a core tool. Core has {len(CORE_TOOL_NAMES)} "
                f"tools; full has {len(all_names)}."
            ),
            "ready": False,
            "profile": active,
        }
    return {
        "ok": False,
        "error": f"unknown tool '{name}'",
        "ready": False,
    }


def _stub_tools_raw() -> list[dict[str, Any]]:
    return [
        {
            "name": "blackbox_doctor",
            "description": "BlackBox inventory. Not PASS. Optional deep/html/out write.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "deep": {"type": "boolean"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_health",
            "description": (
                "Process liveness + shallow session/tool counts. "
                "Health ≠ doctor --deep / ≠ PASS. Optional html/out write."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_holes",
            "description": "Hole map for the active recording session. Hole map ≠ PASS. Optional html/out write.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_readiness",
            "description": "Always ready=false. Lists human-review gaps. Optional html/out write.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_claim",
            "description": "Append claim.assert. Refuses PASS/soak/authentic vocabulary.",
            "inputSchema": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_claims",
            "description": (
                "List/export claim.assert events (optional limit/html/out). "
                "Operator-speech inventory — not PASS / not verification."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_init",
            "description": (
                "Create a sibling recording session under the sessions root. "
                "Does not switch the active MCP recorder. Init ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "label": {"type": "string"},
                    "agent": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_seal",
            "description": (
                "Seal session digests. Optional pack=true writes .bbpack.zip. "
                "Optional skip_proofpack=true skips soft sibling dry-run. Seal ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "pack": {"type": "boolean"},
                    "pack_out": {"type": "string"},
                    "skip_proofpack": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_close",
            "description": (
                "Append session.close on the active session. "
                "Optional seal=true (and pack=true with seal; skip_proofpack with seal). Close/seal ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                    "seal": {"type": "boolean"},
                    "pack": {"type": "boolean"},
                    "pack_out": {"type": "string"},
                    "skip_proofpack": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_summary",
            "description": (
                "Shallow session inventory counts (events/notes/gaps/claims + seal presence). "
                "Optional html/out write. Summary ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_kinds",
            "description": (
                "Event-kind histogram for the active session (optional limit/html/out). "
                "Inventory only — not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_recent",
            "description": (
                "Last N journal events (optional kind/limit/html/out). "
                "Observation window — not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer"},
                    "kind": {"type": "string"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_pairs",
            "description": (
                "Inventory mcp.tools.call/result pairs by call_id (optional html/out). "
                "Unmatched/orphan rows mark capture gaps — not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_failures",
            "description": (
                "Inventory tool is_error results and *.error kinds (optional limit/html/out). "
                "Observation of faults — not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_invoked",
            "description": (
                "Histogram of observed mcp.tools.* names (optional limit/html/out). "
                "Not the stub catalog; not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_tags",
            "description": (
                "Histogram of operator.note tags (optional limit/html/out). "
                "Annotation inventory — not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_span",
            "description": (
                "First→last event wall-clock span (optional html/out). "
                "Observation only — not PASS / not soak."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_find",
            "description": (
                "Lookup journal events by call_id (optional html/out). "
                "Reports pair_status — not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "call_id": {"type": "string"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "required": ["call_id"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_dupes",
            "description": (
                "List reused call_ids (optional limit/html/out). "
                "Capture anomaly inventory — not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_latency",
            "description": (
                "Call→result wall-clock deltas for paired call_ids (optional limit/html/out). "
                "Observation only — not PASS / not soak."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_search",
            "description": (
                "Substring search over kind + payload JSON (requires query; optional kind/limit/html/out). "
                "On-demand observation — not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "kind": {"type": "string"},
                    "limit": {"type": "integer"},
                    "case_sensitive": {"type": "boolean"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_exports",
            "description": (
                "Scan on-disk inspection files and write exports_index (no reseal). "
                "Optional html/out. Exports index ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_verify",
            "description": "Verify seal + chain. ok=true means digests matched — not readiness. Optional html/out write.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_gap",
            "description": "Record capture.gap for an unobserved interval. Contradicts continuity — never PASS.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                    "note": {"type": "string"},
                },
                "required": ["reason"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_gaps",
            "description": (
                "List/export capture.gap events (optional limit/html/out). "
                "Inventory of unobserved intervals — contradicts continuity, not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_event",
            "description": (
                "Append a raw journal event on the active session. "
                "Observation only — never PASS. Optional payload object; optional digest_of for nested digest."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string"},
                    "payload": {"description": "JSON object payload (default {})"},
                    "digest_of": {"description": "Optional value hashed into payload.digest"},
                },
                "required": ["kind"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_tool",
            "description": (
                "Record mcp.tools.call or mcp.tools.result with redacted digests. "
                "Tool record ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "phase": {"type": "string", "description": "call or result"},
                    "name": {"type": "string"},
                    "call_id": {"type": "string"},
                    "arguments": {"description": "Call-phase arguments object/JSON"},
                    "result": {"description": "Result-phase object/JSON"},
                    "is_error": {"type": "boolean"},
                },
                "required": ["phase", "name"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_index",
            "description": (
                "Upsert active session into SQLite index (mode=rebuild for full rescan). "
                "Index ≠ seal. Optional html/out write."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "mode": {"type": "string", "description": "upsert (default) or rebuild"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_query",
            "description": (
                "Query indexed events by kind/tool/call_id. Re-verify JSONL for integrity. "
                "Optional html/out write."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string"},
                    "tool": {"type": "string"},
                    "call_id": {"type": "string"},
                    "session_id": {"type": "string"},
                    "limit": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_report",
            "description": (
                "Operator summary for the active session. Not PASS / not readiness. "
                "Optional html/out write."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_cassette",
            "description": (
                "Export inspection cassette for the active session. "
                "JSON is importable; HTML is inspection-only. Cassette ≠ PASS / ≠ live replay."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_cassette_import",
            "description": (
                "Import cassette.json into a new session dir (default: sessions root). "
                "HTML refused — inspection-only. Import ≠ live replay / ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "cassette": {"type": "string", "description": "Path to cassette.json"},
                    "dest": {
                        "type": "string",
                        "description": "Parent dir for imported session (default: sessions root)",
                    },
                },
                "required": ["cassette"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_diff",
            "description": "Structural ReplayDiff vs another session path. identical ≠ PASS. Optional html/out write.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "other_session": {"type": "string"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "required": ["other_session"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_pack",
            "description": "Zip sealed active session for offline inspection. Requires seal+verify.",
            "inputSchema": {
                "type": "object",
                "properties": {"out": {"type": "string"}},
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_policy",
            "description": (
                "Resolve soft policy profile and/or policy file (dup.blackbox.policy/1). "
                "Inspection only — policy.refuse, never hard ban / never PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "profile": {
                        "type": "string",
                        "description": "default|strict|off (base profile)",
                    },
                    "policy_file": {
                        "type": "string",
                        "description": "Path to YAML/JSON policy file",
                    },
                    "rate_limit": {
                        "type": "integer",
                        "description": "Override max calls (-1 keep file/profile)",
                    },
                    "rate_window": {"type": "number"},
                    "deny_tools": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Extra soft-deny patterns (union with file)",
                    },
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_manifest",
            "description": (
                "Compact inventory of the active session (files/chain/seal). "
                "Inventory ≠ PASS / ≠ authentic. Optional html/out write."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_pack_verify",
            "description": (
                "Verify a .bbpack.zip against pack_manifest digests (no unpack). "
                "ok=true means digests matched — not PASS. Optional html/out write."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "pack": {"type": "string", "description": "Path to .bbpack.zip"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "required": ["pack"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_pack_list",
            "description": (
                "List pack_manifest inventory for a .bbpack.zip (no digest check). "
                "ok=true means readable manifest — not verify / not PASS. Optional html/out."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "pack": {"type": "string", "description": "Path to .bbpack.zip"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "required": ["pack"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_unpack",
            "description": (
                "Extract a .bbpack.zip into a new session dir under dest (default: sessions root). "
                "Inspection only — not live replay / not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "pack": {"type": "string", "description": "Path to .bbpack.zip"},
                    "dest": {
                        "type": "string",
                        "description": "Parent dir for unpacked session (default: sessions root)",
                    },
                },
                "required": ["pack"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_note",
            "description": (
                "Append operator.note to the active session. "
                "Refuses PASS/soak/authentic vocabulary — annotation ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "tag": {"type": "string"},
                },
                "required": ["text"],
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_notes",
            "description": (
                "List/export operator.note events (optional tag/limit/html/out). "
                "Annotation inventory only — not PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "tag": {"type": "string"},
                    "limit": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_sessions",
            "description": (
                "List/export local sessions under the active sessions root. "
                "Inventory only — not PASS. Optional deep/html/out write."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "status": {"type": "string"},
                    "limit": {"type": "integer"},
                    "deep": {"type": "boolean"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_timeline",
            "description": (
                "List/export active-session events (kind/limit/since_seq; optional html write). "
                "Timeline ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string"},
                    "limit": {"type": "integer"},
                    "since_seq": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_lint",
            "description": (
                "Honesty vocabulary lint (bans PASS/soak theatre). "
                "ok=true means no banned phrases — not product PASS. Optional html/out write."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Files/dirs to scan (default: [.])",
                    },
                    "text": {"type": "string", "description": "Inline text lint (overrides paths)"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_tools",
            "description": (
                "List/export stable MCP stub tool catalog (dup.blackbox.tools/1). "
                "Listing tools ≠ PASS. Optional html/out write."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_prune",
            "description": (
                "Dry-run prune plan for the sessions root (dup.blackbox.prune/1). "
                "MCP never deletes — confirm/apply refused. Optional html/out write. Prune ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "older_than_days": {"type": "number"},
                    "include_sealed": {"type": "boolean"},
                    "confirm": {
                        "type": "boolean",
                        "description": "Must be false/omitted — MCP refuses delete",
                    },
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_watch",
            "description": (
                "Finite watch snapshot of the active session (--once backlog). "
                "Optional kind/since_seq/max_events; optional html/out. Live infinite tail not supported. Watch ≠ PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string"},
                    "since_seq": {"type": "integer"},
                    "max_events": {"type": "integer"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_proofpack",
            "description": (
                "Optional sibling ProofPack seal of events.jsonl (requires blackbox seal + proofpack on PATH). "
                "Soft refuse if missing. Sibling ≠ PASS / ≠ merged MCP. Optional dry_run; optional html/out."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "dry_run": {"type": "boolean"},
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "blackbox_redact",
            "description": (
                "Preview secret-key redaction + digest for a JSON object. "
                "Does not store original secrets. Preview ≠ PASS. Optional html/out."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "payload": {
                        "description": "JSON object/array/value to redact (preferred)",
                    },
                    "text": {
                        "type": "string",
                        "description": "JSON text if payload omitted",
                    },
                    "html": {"type": "boolean"},
                    "out": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
    ]


def _handle_stub(recorder: Recorder, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if name == "blackbox_doctor":
        from pathlib import Path as _Path

        from dup_blackbox.doctor import run_doctor, write_doctor

        deep = bool(args.get("deep"))
        root = recorder.journal.root.parent
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = _Path(out) if out else root / ("doctor.html" if fmt == "html" else "doctor.json")
            data = write_doctor(root, dest, fmt=fmt, deep=deep)
        else:
            data = run_doctor(sessions_root=root, deep=deep)
        data["session"] = str(recorder.journal.root)
        return data
    if name == "blackbox_health":
        from pathlib import Path as _Path

        from dup_blackbox.doctor import run_health, write_health

        root = recorder.journal.root.parent
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = _Path(out) if out else root / ("health.html" if fmt == "html" else "health.json")
            return write_health(root, dest, fmt=fmt)
        return run_health(sessions_root=root)
    if name == "blackbox_holes":
        from pathlib import Path as _Path

        from dup_blackbox.holes import build_hole_map, write_holes

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("hole_map.html" if fmt == "html" else "hole_map.json")
            )
            return write_holes(recorder.journal, dest, fmt=fmt)
        return build_hole_map(recorder.journal)
    if name == "blackbox_readiness":
        from pathlib import Path as _Path

        from dup_blackbox.claims import evaluate_readiness, write_readiness

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("readiness.html" if fmt == "html" else "readiness.json")
            )
            return write_readiness(recorder.journal, dest, fmt=fmt)
        return evaluate_readiness(recorder.journal)
    if name == "blackbox_summary":
        from pathlib import Path as _Path

        from dup_blackbox.summary import build_summary, write_summary

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("summary.html" if fmt == "html" else "summary.json")
            )
            return write_summary(recorder.journal, dest, fmt=fmt)
        return build_summary(recorder.journal)
    if name == "blackbox_kinds":
        from pathlib import Path as _Path

        from dup_blackbox.kinds import build_kinds, write_kinds

        try:
            limit = int(args.get("limit") or 0)
        except (TypeError, ValueError):
            limit = 0
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("kinds.html" if fmt == "html" else "kinds.json")
            )
            return write_kinds(recorder.journal, dest, fmt=fmt, limit=limit)
        return build_kinds(recorder.journal, limit=limit)
    if name == "blackbox_recent":
        from pathlib import Path as _Path

        from dup_blackbox.recent import build_recent, write_recent

        try:
            limit = int(args.get("limit") or 20)
        except (TypeError, ValueError):
            limit = 20
        kind = str(args.get("kind") or "")
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("recent.html" if fmt == "html" else "recent.json")
            )
            return write_recent(recorder.journal, dest, fmt=fmt, limit=limit, kind=kind)
        return build_recent(recorder.journal, limit=limit, kind=kind)
    if name == "blackbox_pairs":
        from pathlib import Path as _Path

        from dup_blackbox.pairs import build_pairs, write_pairs

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("pairs.html" if fmt == "html" else "pairs.json")
            )
            return write_pairs(recorder.journal, dest, fmt=fmt)
        return build_pairs(recorder.journal)
    if name == "blackbox_failures":
        from pathlib import Path as _Path

        from dup_blackbox.failures import build_failures, write_failures

        try:
            limit = int(args.get("limit") or 0)
        except (TypeError, ValueError):
            limit = 0
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root
                / ("failures.html" if fmt == "html" else "failures.json")
            )
            return write_failures(recorder.journal, dest, fmt=fmt, limit=limit)
        return build_failures(recorder.journal, limit=limit)
    if name == "blackbox_invoked":
        from pathlib import Path as _Path

        from dup_blackbox.invoked import build_invoked, write_invoked

        try:
            limit = int(args.get("limit") or 0)
        except (TypeError, ValueError):
            limit = 0
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root
                / ("invoked.html" if fmt == "html" else "invoked.json")
            )
            return write_invoked(recorder.journal, dest, fmt=fmt, limit=limit)
        return build_invoked(recorder.journal, limit=limit)
    if name == "blackbox_tags":
        from pathlib import Path as _Path

        from dup_blackbox.tags import build_tags, write_tags

        try:
            limit = int(args.get("limit") or 0)
        except (TypeError, ValueError):
            limit = 0
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("tags.html" if fmt == "html" else "tags.json")
            )
            return write_tags(recorder.journal, dest, fmt=fmt, limit=limit)
        return build_tags(recorder.journal, limit=limit)
    if name == "blackbox_span":
        from pathlib import Path as _Path

        from dup_blackbox.span import build_span, write_span

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("span.html" if fmt == "html" else "span.json")
            )
            return write_span(recorder.journal, dest, fmt=fmt)
        return build_span(recorder.journal)
    if name == "blackbox_find":
        from pathlib import Path as _Path

        from dup_blackbox.find import FindError, build_find, write_find

        call_id = str(args.get("call_id") or "")
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        try:
            if want_html or out:
                fmt = "html" if want_html or out.lower().endswith(".html") else "json"
                dest = (
                    _Path(out)
                    if out
                    else recorder.journal.root
                    / ("find.html" if fmt == "html" else "find.json")
                )
                return write_find(recorder.journal, dest, call_id, fmt=fmt)
            return build_find(recorder.journal, call_id)
        except FindError as exc:
            return {"ok": False, "ready": False, "error": str(exc)}
    if name == "blackbox_dupes":
        from pathlib import Path as _Path

        from dup_blackbox.dupes import build_dupes, write_dupes

        try:
            limit = int(args.get("limit") or 0)
        except (TypeError, ValueError):
            limit = 0
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("dupes.html" if fmt == "html" else "dupes.json")
            )
            return write_dupes(recorder.journal, dest, fmt=fmt, limit=limit)
        return build_dupes(recorder.journal, limit=limit)
    if name == "blackbox_latency":
        from pathlib import Path as _Path

        from dup_blackbox.latency import build_latency, write_latency

        try:
            limit = int(args.get("limit") or 0)
        except (TypeError, ValueError):
            limit = 0
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root
                / ("latency.html" if fmt == "html" else "latency.json")
            )
            return write_latency(recorder.journal, dest, fmt=fmt, limit=limit)
        return build_latency(recorder.journal, limit=limit)
    if name == "blackbox_search":
        from pathlib import Path as _Path

        from dup_blackbox.search import SearchError, build_search, write_search

        query = str(args.get("query") or "")
        kind = str(args.get("kind") or "")
        try:
            limit = int(args.get("limit") or 50)
        except (TypeError, ValueError):
            limit = 50
        case_sensitive = bool(args.get("case_sensitive"))
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        try:
            if want_html or out:
                fmt = "html" if want_html or out.lower().endswith(".html") else "json"
                dest = (
                    _Path(out)
                    if out
                    else recorder.journal.root
                    / ("search.html" if fmt == "html" else "search.json")
                )
                return write_search(
                    recorder.journal,
                    dest,
                    query,
                    fmt=fmt,
                    kind=kind,
                    limit=limit,
                    case_sensitive=case_sensitive,
                )
            return build_search(
                recorder.journal,
                query,
                kind=kind,
                limit=limit,
                case_sensitive=case_sensitive,
            )
        except SearchError as exc:
            return {"ok": False, "ready": False, "error": str(exc)}
    if name == "blackbox_exports":
        from pathlib import Path as _Path

        from dup_blackbox.exports_index import write_session_exports_index

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        fmt = "html" if want_html or (out and out.lower().endswith(".html")) else "json"
        dest = (
            _Path(out)
            if out
            else recorder.journal.root
            / ("exports_index.html" if fmt == "html" else "exports_index.json")
        )
        return write_session_exports_index(recorder.journal, dest, fmt=fmt)
    if name == "blackbox_claim":
        from dup_blackbox.claims import assert_claim
        from dup_blackbox.errors import ClaimError

        try:
            return assert_claim(recorder.journal, str(args.get("text") or ""))
        except ClaimError as exc:
            return {"ok": False, "error": str(exc), "ready": False}
    if name == "blackbox_claims":
        from pathlib import Path as _Path

        from dup_blackbox.claims import list_claims, write_claims

        try:
            limit = int(args.get("limit") or 0)
        except (TypeError, ValueError):
            limit = 0
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("claims.html" if fmt == "html" else "claims.json")
            )
            return write_claims(recorder.journal, dest, fmt=fmt, limit=limit)
        return list_claims(recorder.journal, limit=limit)
    if name == "blackbox_init":
        from dup_blackbox.journal import SessionJournal as _SJ

        label = str(args.get("label") or "mcp").strip() or "mcp"
        agent = str(args.get("agent") or "mcp-shim").strip() or "mcp-shim"
        created = _SJ.create(recorder.journal.root.parent, label=label, agent=agent)
        meta = created.read_meta()
        return {
            "ok": True,
            "ready": False,
            "session": str(created.root),
            "session_id": meta.get("session_id"),
            "status": meta.get("status"),
            "active_session": str(recorder.journal.root),
            "honesty": (
                "Sibling session created — active MCP recorder unchanged. "
                "Init ≠ PASS / ≠ soak / ≠ authentic."
            ),
        }
    if name == "blackbox_close":
        from pathlib import Path as _Path

        from dup_blackbox.errors import BlackBoxError
        from dup_blackbox.index import upsert_session
        from dup_blackbox.pack import pack_session
        from dup_blackbox.seal import seal_session

        reason = str(args.get("reason") or "mcp").strip() or "mcp"
        want_seal = bool(args.get("seal"))
        want_pack = bool(args.get("pack"))
        if want_pack and not want_seal:
            return {
                "ok": False,
                "error": "refuse: pack requires seal (pack needs a sealed session)",
                "ready": False,
            }
        ev = recorder.journal.append("session.close", {"reason": reason})
        out_close: dict[str, Any] = {
            "ok": True,
            "seq": ev.seq,
            "ready": False,
            "status": "closed",
            "honesty": "session.close — not PASS / not soak / not authentic.",
        }
        if not want_seal:
            meta = recorder.journal.read_meta()
            if meta.get("status") != "sealed":
                meta["status"] = "closed"
                recorder.journal.write_meta(meta)
            out_close["status"] = meta.get("status")
            return out_close
        seal = seal_session(
            recorder.journal, skip_proofpack=bool(args.get("skip_proofpack"))
        )
        index_note: dict[str, Any] | None = None
        try:
            index_note = upsert_session(recorder.journal)
        except Exception as exc:  # noqa: BLE001 — seal committed; index is cache-only
            index_note = {"ok": False, "error": str(exc), "ready": False}
        out_close.update(
            {
                "status": "sealed",
                "seal_sha256": seal.get("seal_sha256"),
                "manifest": seal.get("manifest"),
                "exports": seal.get("exports"),
                "proofpack": seal.get("proofpack"),
                "index": index_note,
                "honesty": "session.close + seal — seal ≠ PASS / ≠ authentic.",
            }
        )
        if want_pack:
            pack_out = str(args.get("pack_out") or "").strip()
            dest = (
                _Path(pack_out)
                if pack_out
                else recorder.journal.root.parent / f"{recorder.journal.root.name}.bbpack.zip"
            )
            try:
                out_close["pack"] = pack_session(recorder.journal, dest)
            except BlackBoxError as exc:
                out_close["ok"] = False
                out_close["error"] = str(exc)
                out_close["pack"] = {"ok": False, "ready": False, "error": str(exc)}
        return out_close
    if name == "blackbox_seal":
        from pathlib import Path as _Path

        from dup_blackbox.errors import BlackBoxError
        from dup_blackbox.index import upsert_session
        from dup_blackbox.pack import pack_session
        from dup_blackbox.seal import seal_session

        seal = seal_session(
            recorder.journal, skip_proofpack=bool(args.get("skip_proofpack"))
        )
        index_note: dict[str, Any] | None = None
        try:
            index_note = upsert_session(recorder.journal)
        except Exception as exc:  # noqa: BLE001 — seal already committed; index is cache-only
            index_note = {"ok": False, "error": str(exc), "ready": False}
        out: dict[str, Any] = {
            "ok": True,
            "seal_sha256": seal.get("seal_sha256"),
            "events": seal.get("events"),
            "residual_count": seal.get("residual_count"),
            "manifest": seal.get("manifest"),
            "exports": seal.get("exports"),
            "proofpack": seal.get("proofpack"),
            "index": index_note,
            "ready": False,
            "honesty": seal.get("honesty"),
        }
        if bool(args.get("pack")):
            pack_out = str(args.get("pack_out") or "").strip()
            dest = (
                _Path(pack_out)
                if pack_out
                else recorder.journal.root.parent / f"{recorder.journal.root.name}.bbpack.zip"
            )
            try:
                out["pack"] = pack_session(recorder.journal, dest)
            except BlackBoxError as exc:
                out["ok"] = False
                out["error"] = str(exc)
                out["pack"] = {"ok": False, "ready": False, "error": str(exc)}
        return out
    if name == "blackbox_verify":
        from pathlib import Path as _Path

        from dup_blackbox.errors import SealError
        from dup_blackbox.seal import verify_session, write_verify

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        try:
            if want_html or out:
                fmt = "html" if want_html or out.lower().endswith(".html") else "json"
                dest = (
                    _Path(out)
                    if out
                    else recorder.journal.root / ("verify.html" if fmt == "html" else "verify.json")
                )
                return write_verify(recorder.journal, dest, fmt=fmt)
            return verify_session(recorder.journal)
        except SealError as exc:
            return {"ok": False, "error": str(exc), "ready": False}
    if name == "blackbox_gap":
        reason = str(args.get("reason") or "").strip()
        if not reason:
            return {"ok": False, "error": "refuse: capture.gap requires reason", "ready": False}
        ev = recorder.journal.append(
            "capture.gap",
            {
                "reason": reason,
                "note": str(args.get("note") or ""),
                "ready": False,
                "honesty": "capture.gap marks unobserved interval — never PASS.",
            },
        )
        return {
            "ok": True,
            "seq": ev.seq,
            "event_hash": ev.event_hash,
            "kind": "capture.gap",
            "ready": False,
            "honesty": "capture.gap recorded — continuity contradicted, not a grade.",
        }
    if name == "blackbox_gaps":
        from pathlib import Path as _Path

        from dup_blackbox.gaps import list_gaps, write_gaps

        try:
            limit = int(args.get("limit") or 0)
        except (TypeError, ValueError):
            limit = 0
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("gaps.html" if fmt == "html" else "gaps.json")
            )
            return write_gaps(recorder.journal, dest, fmt=fmt, limit=limit)
        return list_gaps(recorder.journal, limit=limit)
    if name == "blackbox_event":
        from dup_blackbox.errors import BlackBoxError
        from dup_blackbox.record import append_event

        kind = str(args.get("kind") or "")
        payload = args.get("payload")
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return {"ok": False, "error": "refuse: payload must be object", "ready": False}
        try:
            return append_event(
                recorder.journal,
                kind,
                payload=payload,
                digest_of=args.get("digest_of"),
            )
        except BlackBoxError as exc:
            return {"ok": False, "error": str(exc), "ready": False}
    if name == "blackbox_tool":
        from dup_blackbox.errors import BlackBoxError
        from dup_blackbox.record import record_tool

        try:
            return record_tool(
                recorder.journal,
                phase=str(args.get("phase") or ""),
                name=str(args.get("name") or ""),
                call_id=str(args.get("call_id") or ""),
                arguments=args.get("arguments"),
                result=args.get("result"),
                is_error=bool(args.get("is_error")),
            )
        except BlackBoxError as exc:
            return {"ok": False, "error": str(exc), "ready": False}
    if name == "blackbox_index":
        from pathlib import Path as _Path

        from dup_blackbox.index import rebuild_index, upsert_session, write_index_report

        mode = str(args.get("mode") or "upsert").strip().lower()
        root = recorder.journal.root.parent
        if mode == "rebuild":
            data = rebuild_index(root)
        else:
            data = upsert_session(recorder.journal)
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = _Path(out) if out else root / ("index.html" if fmt == "html" else "index.json")
            return write_index_report(data, dest, fmt=fmt)
        return data
    if name == "blackbox_query":
        from pathlib import Path as _Path

        from dup_blackbox.index import default_index_path, query_index, write_query

        root = recorder.journal.root.parent
        kind = str(args.get("kind") or "")
        tool = str(args.get("tool") or "")
        call_id = str(args.get("call_id") or "")
        session_id = str(args.get("session_id") or "")
        limit = int(args.get("limit") or 100)
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        db = default_index_path(root)
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = _Path(out) if out else root / ("query.html" if fmt == "html" else "query.json")
            return write_query(
                db,
                dest,
                fmt=fmt,
                kind=kind,
                tool=tool,
                call_id=call_id,
                session_id=session_id,
                limit=limit,
            )
        return query_index(
            db,
            kind=kind,
            tool=tool,
            call_id=call_id,
            session_id=session_id,
            limit=limit,
        )
    if name == "blackbox_report":
        from pathlib import Path as _Path

        from dup_blackbox.report import build_report, write_report

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("report.html" if fmt == "html" else "report.json")
            )
            return write_report(recorder.journal, dest, fmt=fmt)
        return build_report(recorder.journal)
    if name == "blackbox_cassette":
        from pathlib import Path as _Path

        from dup_blackbox.cassette import export_cassette

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        fmt = "html" if want_html or (out and out.lower().endswith(".html")) else "json"
        dest = (
            _Path(out)
            if out
            else recorder.journal.root / ("cassette.html" if fmt == "html" else "cassette.json")
        )
        return export_cassette(recorder.journal, dest, fmt=fmt)
    if name == "blackbox_cassette_import":
        from pathlib import Path as _Path

        from dup_blackbox.cassette import import_cassette
        from dup_blackbox.errors import BlackBoxError, SessionError

        cass = str(args.get("cassette") or "").strip()
        if not cass:
            return {"ok": False, "error": "refuse: cassette path required", "ready": False}
        dest_raw = str(args.get("dest") or "").strip()
        dest_root = _Path(dest_raw) if dest_raw else recorder.journal.root.parent
        try:
            journal = import_cassette(_Path(cass), dest_root)
        except (BlackBoxError, SessionError) as exc:
            return {"ok": False, "error": str(exc), "ready": False}
        meta = journal.read_meta()
        return {
            "ok": True,
            "ready": False,
            "session": str(journal.root),
            "session_id": meta.get("session_id"),
            "status": meta.get("status"),
            "honesty": meta.get("honesty")
            or "Imported for inspection — not live MCP replay / not PASS.",
        }
    if name == "blackbox_diff":
        from pathlib import Path as _Path

        from dup_blackbox.journal import SessionJournal as _SJ
        from dup_blackbox.replay_diff import diff_sessions, write_diff

        other = str(args.get("other_session") or "").strip()
        if not other:
            return {"ok": False, "error": "refuse: other_session required", "ready": False}
        try:
            right = _SJ.open(_Path(other))
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc), "ready": False}
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("replay_diff.html" if fmt == "html" else "replay_diff.json")
            )
            return write_diff(recorder.journal, right, dest, fmt=fmt)
        return diff_sessions(recorder.journal, right)
    if name == "blackbox_pack":
        from pathlib import Path as _Path

        from dup_blackbox.errors import BlackBoxError
        from dup_blackbox.pack import pack_session

        out = str(args.get("out") or "").strip()
        dest = (
            _Path(out)
            if out
            else recorder.journal.root.parent / f"{recorder.journal.root.name}.bbpack.zip"
        )
        try:
            return pack_session(recorder.journal, dest)
        except BlackBoxError as exc:
            return {"ok": False, "error": str(exc), "ready": False}
    if name == "blackbox_policy":
        from pathlib import Path as _Path

        from dup_blackbox.policy import resolve_runtime_policy, write_policy_report

        profile = str(args.get("profile") or "default").strip() or "default"
        policy_file = str(args.get("policy_file") or "").strip()
        rate_limit = args.get("rate_limit", -1)
        try:
            rate_limit_i = int(rate_limit) if rate_limit is not None else -1
        except (TypeError, ValueError):
            return {"ok": False, "error": "refuse: rate_limit must be int", "ready": False}
        rate_window = args.get("rate_window", 60.0)
        try:
            rate_window_f = float(rate_window) if rate_window is not None else 60.0
        except (TypeError, ValueError):
            return {"ok": False, "error": "refuse: rate_window must be number", "ready": False}
        deny_raw = args.get("deny_tools") or []
        if deny_raw and not isinstance(deny_raw, list):
            return {"ok": False, "error": "refuse: deny_tools must be a list", "ready": False}
        try:
            limiter, deny, spec = resolve_runtime_policy(
                profile=profile,
                policy_file=_Path(policy_file) if policy_file else None,
                rate_limit=rate_limit_i,
                rate_window=rate_window_f,
                deny_tools=[str(x) for x in deny_raw],
            )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            return {"ok": False, "error": str(exc), "ready": False}
        data = {
            "ok": True,
            "ready": False,
            **spec.to_public(),
            "limiter": None
            if limiter is None
            else {"max_calls": limiter.max_calls, "window_sec": limiter.window_sec},
            "deny_patterns": list(deny.patterns),
            "honesty": (
                "Resolved soft policy for inspection only — policy.refuse, "
                "never hard ban / never PASS."
            ),
        }
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root.parent / ("policy.html" if fmt == "html" else "policy.json")
            )
            return write_policy_report(data, dest, fmt=fmt)
        return data
    if name == "blackbox_manifest":
        from pathlib import Path as _Path

        from dup_blackbox.manifest import build_manifest, write_manifest

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("manifest.html" if fmt == "html" else "manifest.json")
            )
            return write_manifest(recorder.journal, dest, fmt=fmt)
        return build_manifest(recorder.journal)
    if name == "blackbox_pack_verify":
        from pathlib import Path as _Path

        from dup_blackbox.errors import BlackBoxError
        from dup_blackbox.pack import verify_pack, write_pack_verify

        pack = str(args.get("pack") or "").strip()
        if not pack:
            return {"ok": False, "error": "refuse: pack path required", "ready": False}
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        try:
            zpath = _Path(pack)
            if want_html or out:
                fmt = "html" if want_html or out.lower().endswith(".html") else "json"
                dest = (
                    _Path(out)
                    if out
                    else zpath.parent
                    / (zpath.name + (".pack-verify.html" if fmt == "html" else ".pack-verify.json"))
                )
                return write_pack_verify(zpath, dest, fmt=fmt)
            return verify_pack(zpath)
        except BlackBoxError as exc:
            return {"ok": False, "error": str(exc), "ready": False}
    if name == "blackbox_pack_list":
        from pathlib import Path as _Path

        from dup_blackbox.errors import BlackBoxError
        from dup_blackbox.pack import list_pack, write_pack_list

        pack = str(args.get("pack") or "").strip()
        if not pack:
            return {"ok": False, "error": "refuse: pack path required", "ready": False}
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        try:
            zpath = _Path(pack)
            if want_html or out:
                fmt = "html" if want_html or out.lower().endswith(".html") else "json"
                dest = (
                    _Path(out)
                    if out
                    else zpath.parent
                    / (zpath.name + (".pack-list.html" if fmt == "html" else ".pack-list.json"))
                )
                return write_pack_list(zpath, dest, fmt=fmt)
            return list_pack(zpath)
        except BlackBoxError as exc:
            return {"ok": False, "error": str(exc), "ready": False}
    if name == "blackbox_unpack":
        from pathlib import Path as _Path

        from dup_blackbox.errors import BlackBoxError, SessionError
        from dup_blackbox.pack import unpack_session

        pack = str(args.get("pack") or "").strip()
        if not pack:
            return {"ok": False, "error": "refuse: pack path required", "ready": False}
        dest_raw = str(args.get("dest") or "").strip()
        dest_root = _Path(dest_raw) if dest_raw else recorder.journal.root.parent
        try:
            journal = unpack_session(_Path(pack), dest_root)
        except (BlackBoxError, SessionError) as exc:
            return {"ok": False, "error": str(exc), "ready": False}
        meta = journal.read_meta()
        return {
            "ok": True,
            "ready": False,
            "session": str(journal.root),
            "session_id": meta.get("session_id"),
            "status": meta.get("status"),
            "honesty": meta.get("honesty")
            or "Unpacked pack — inspection only, not live replay / not PASS.",
        }
    if name == "blackbox_note":
        from dup_blackbox.notes import NoteError, append_note

        try:
            return append_note(
                recorder.journal,
                str(args.get("text") or ""),
                tag=str(args.get("tag") or ""),
            )
        except NoteError as exc:
            return {"ok": False, "error": str(exc), "ready": False}
    if name == "blackbox_notes":
        from pathlib import Path as _Path

        from dup_blackbox.notes import list_notes, write_notes

        try:
            limit = int(args.get("limit") or 0)
        except (TypeError, ValueError):
            limit = 0
        tag = str(args.get("tag") or "")
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("notes.html" if fmt == "html" else "notes.json")
            )
            return write_notes(recorder.journal, dest, fmt=fmt, tag=tag, limit=limit)
        return list_notes(recorder.journal, tag=tag, limit=limit)
    if name == "blackbox_sessions":
        from pathlib import Path as _Path

        from dup_blackbox.sessions import list_sessions, write_sessions

        try:
            limit = int(args.get("limit") or 0)
        except (TypeError, ValueError):
            return {"ok": False, "error": "refuse: limit must be int", "ready": False}
        root = recorder.journal.root.parent
        status = str(args.get("status") or "")
        deep = bool(args.get("deep"))
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = _Path(out) if out else root / ("sessions.html" if fmt == "html" else "sessions.json")
            return write_sessions(root, dest, fmt=fmt, status=status, limit=limit, deep=deep)
        return list_sessions(root, status=status, limit=limit, deep=deep)
    if name == "blackbox_lint":
        from pathlib import Path as _Path

        from dup_blackbox.honesty_lint import lint_paths, lint_text, write_lint_report

        text = str(args.get("text") or "")
        if text:
            findings = lint_text(text, source="<mcp>")
            data: dict[str, Any] = {
                "schema": "dup.blackbox.lint/1",
                "ok": len(findings) == 0,
                "ready": False,
                "scanned": 1,
                "findings": findings,
                "honesty": "Inline text lint — ok≠PASS / ≠ soak.",
            }
        else:
            raw_paths = args.get("paths")
            if raw_paths is None:
                path_list = ["."]
            elif isinstance(raw_paths, list):
                path_list = [str(p) for p in raw_paths]
            else:
                return {"ok": False, "error": "refuse: paths must be a list", "ready": False}
            if not path_list:
                path_list = ["."]
            data = lint_paths([_Path(p) for p in path_list])
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root.parent / ("lint.html" if fmt == "html" else "lint.json")
            )
            return write_lint_report(data, dest, fmt=fmt)
        return data
    if name == "blackbox_tools":
        from pathlib import Path as _Path

        from dup_blackbox.tools_catalog import build_tools_catalog, write_tools_catalog

        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root.parent / ("tools.html" if fmt == "html" else "tools.json")
            )
            return write_tools_catalog(dest, fmt=fmt)
        return build_tools_catalog()
    if name == "blackbox_prune":
        from pathlib import Path as _Path

        from dup_blackbox.prune import plan_prune, write_prune_plan

        if bool(args.get("confirm")):
            return {
                "ok": False,
                "error": "refuse: MCP blackbox_prune is dry-run plan only — confirm/delete not allowed",
                "ready": False,
            }
        try:
            older = float(args.get("older_than_days") if args.get("older_than_days") is not None else 30.0)
        except (TypeError, ValueError):
            return {"ok": False, "error": "refuse: older_than_days must be number", "ready": False}
        include_sealed = bool(args.get("include_sealed"))
        root = recorder.journal.root.parent
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = _Path(out) if out else root / ("prune.html" if fmt == "html" else "prune.json")
            return write_prune_plan(
                root,
                dest,
                fmt=fmt,
                older_than_days=older,
                include_sealed=include_sealed,
            )
        plan = plan_prune(root, older_than_days=older, include_sealed=include_sealed)
        plan["dry_run"] = True
        return plan
    if name == "blackbox_watch":
        from pathlib import Path as _Path

        from dup_blackbox.watch import build_watch_snapshot, write_watch_snapshot

        kind = str(args.get("kind") or "")
        try:
            since_seq = int(args.get("since_seq") or 0)
            max_events = int(args.get("max_events") or 0)
        except (TypeError, ValueError):
            return {"ok": False, "error": "refuse: since_seq/max_events must be int", "ready": False}
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("watch.html" if fmt == "html" else "watch.json")
            )
            return write_watch_snapshot(
                recorder.journal,
                dest,
                fmt=fmt,
                kind=kind,
                since_seq=since_seq,
                max_events=max_events,
            )
        return build_watch_snapshot(
            recorder.journal, kind=kind, since_seq=since_seq, max_events=max_events
        )
    if name == "blackbox_proofpack":
        from pathlib import Path as _Path

        from dup_blackbox.proofpack_bridge import (
            ProofPackBridgeError,
            seal_session_with_proofpack,
            write_proofpack_report,
        )

        try:
            note = seal_session_with_proofpack(
                recorder.journal, dry_run=bool(args.get("dry_run"))
            )
        except ProofPackBridgeError as exc:
            return {"ok": False, "error": str(exc), "ready": False}
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root
                / ("proofpack_bridge.html" if fmt == "html" else "proofpack_bridge.json")
            )
            return write_proofpack_report(note, dest, fmt=fmt)
        return note
    if name == "blackbox_redact":
        import json as _json
        from pathlib import Path as _Path

        from dup_blackbox.redact import preview_redact, write_redact_report

        if "payload" in args and args.get("payload") is not None:
            value = args.get("payload")
        else:
            text = str(args.get("text") or "").strip()
            if not text:
                return {
                    "ok": False,
                    "error": "refuse: blackbox_redact requires payload or text",
                    "ready": False,
                }
            try:
                value = _json.loads(text)
            except _json.JSONDecodeError as exc:
                return {
                    "ok": False,
                    "error": f"refuse: invalid JSON text: {exc}",
                    "ready": False,
                }
        data = preview_redact(value)
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html or out.lower().endswith(".html") else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root.parent
                / ("redact.html" if fmt == "html" else "redact.json")
            )
            return write_redact_report(data, dest, fmt=fmt)
        return data
    if name == "blackbox_timeline":
        from pathlib import Path as _Path

        from dup_blackbox.timeline import build_timeline, write_timeline

        try:
            limit = int(args.get("limit") or 0)
            since_seq = int(args.get("since_seq") or 0)
        except (TypeError, ValueError):
            return {"ok": False, "error": "refuse: limit/since_seq must be int", "ready": False}
        kind = str(args.get("kind") or "")
        want_html = bool(args.get("html"))
        out = str(args.get("out") or "").strip()
        if want_html or out:
            fmt = "html" if want_html else "json"
            dest = (
                _Path(out)
                if out
                else recorder.journal.root / ("timeline.html" if fmt == "html" else "timeline.json")
            )
            return write_timeline(
                recorder.journal,
                dest,
                fmt=fmt,
                kind=kind,
                limit=limit,
                since_seq=since_seq,
            )
        return build_timeline(
            recorder.journal,
            kind=kind,
            limit=limit,
            since_seq=since_seq,
            hash_chars=0,
        )
    return {"ok": False, "error": f"unknown tool {name}", "ready": False}


def _soft_refuse(
    recorder: Recorder,
    *,
    sealed: bool,
    req_id: Any,
    name: str,
    reason: str,
    policy: dict[str, Any],
) -> None:
    if not sealed:
        recorder.event(
            "policy.refuse",
            {
                "reason": reason,
                "name": name,
                "ready": False,
                **{k: policy.get(k) for k in ("pattern", "count", "max_calls") if k in policy},
            },
        )
    data = {
        "ok": False,
        "error": f"refuse: soft {reason}",
        "policy": policy,
        "ready": False,
    }
    _write(
        {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}],
                "isError": True,
            },
        }
    )


def serve_stub(
    recorder: Recorder,
    limiter: RateLimiter | None = None,
    deny: ToolDenyList | None = None,
    profile: str | None = None,
) -> int:
    active_profile = _PROFILE if profile is None else profile
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            _write({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}})
            continue
        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}
        if method == "initialize":
            _write(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": params.get("protocolVersion") or "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": SERVER_INFO,
                    },
                }
            )
            continue
        if method == "notifications/initialized" or str(method).startswith("notifications/"):
            continue
        if method == "tools/list":
            _write(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"tools": _tools_for_session(profile=active_profile)},
                }
            )
            continue
        if method == "tools/call":
            name = str(params.get("name") or "")
            arguments = params.get("arguments") or {}
            if not isinstance(arguments, dict):
                arguments = {}
            sealed = recorder.journal.read_meta().get("status") == "sealed"
            if deny is not None:
                denied = deny.check(name)
                if not denied.get("allowed"):
                    _soft_refuse(
                        recorder,
                        sealed=sealed,
                        req_id=req_id,
                        name=name,
                        reason="tool_deny",
                        policy=denied,
                    )
                    continue
            if limiter is not None:
                decision = limiter.allow()
                if not decision.get("allowed"):
                    _soft_refuse(
                        recorder,
                        sealed=sealed,
                        req_id=req_id,
                        name=name,
                        reason="rate_limit",
                        policy=decision,
                    )
                    continue
            gated = _profile_gate_error(name, profile=active_profile)
            if gated is not None:
                _write(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [
                                {
                                    "type": "text",
                                    "text": json.dumps(gated, ensure_ascii=False, indent=2),
                                }
                            ],
                            "isError": True,
                        },
                    }
                )
                continue
            if sealed and name == "blackbox_seal":
                data = {"ok": False, "error": "refuse: session already sealed", "ready": False}
                _write(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [
                                {"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}
                            ],
                            "isError": True,
                        },
                    }
                )
                continue
            if sealed:
                # Read-only after seal — mutating tools must JSON-refuse, never kill stdio.
                try:
                    data = _handle_stub(recorder, name, arguments)
                except BlackBoxError as exc:
                    data = {"ok": False, "error": str(exc), "ready": False}
                is_err = bool(data.get("ok") is False and "error" in data)
                _write(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [
                                {"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}
                            ],
                            "isError": is_err,
                        },
                    }
                )
                continue

            call_id = uuid.uuid4().hex[:12]
            recorder.event(
                "mcp.tools.call",
                {
                    "call_id": call_id,
                    "name": name,
                    "arguments_digest": digest_safe_payload(arguments),
                },
            )
            if name == "blackbox_seal":
                # Pair the call before freezing events.jsonl; no post-seal append.
                recorder.event(
                    "mcp.tools.result",
                    {
                        "call_id": call_id,
                        "name": name,
                        "is_error": False,
                        "result_digest": digest_safe_payload({"action": "blackbox_seal"}),
                    },
                )
                try:
                    data = _handle_stub(recorder, name, arguments)
                except BlackBoxError as exc:
                    data = {"ok": False, "error": str(exc), "ready": False}
                is_err = bool(data.get("ok") is False and "error" in data)
            else:
                try:
                    data = _handle_stub(recorder, name, arguments)
                except BlackBoxError as exc:
                    data = {"ok": False, "error": str(exc), "ready": False}
                is_err = bool(data.get("ok") is False and "error" in data)
                recorder.event(
                    "mcp.tools.result",
                    {
                        "call_id": call_id,
                        "name": name,
                        "is_error": is_err,
                        "result_digest": digest_safe_payload(data),
                    },
                )
            _write(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}],
                        "isError": is_err,
                    },
                }
            )
            continue
        if method == "ping":
            _write({"jsonrpc": "2.0", "id": req_id, "result": {}})
            continue
        _write(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        )
    return 0


def serve_upstream(
    recorder: Recorder,
    upstream: list[str],
    limiter: RateLimiter | None = None,
    deny: ToolDenyList | None = None,
) -> int:
    """Line-proxy to upstream MCP; record tools/call + tools result envelopes."""
    proc = subprocess.Popen(
        upstream,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=sys.stderr,
        text=True,
        bufsize=1,
    )
    assert proc.stdin and proc.stdout
    pending: dict[Any, dict[str, Any]] = {}

    def reader() -> None:
        for line in proc.stdout:
            line = line.rstrip("\n")
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                sys.stdout.write(line + "\n")
                sys.stdout.flush()
                continue
            if "id" in msg and msg["id"] in pending and ("result" in msg or "error" in msg):
                meta = pending.pop(msg["id"])
                if "error" in msg:
                    is_error = True
                    digest_src: Any = msg.get("error")
                else:
                    result = msg.get("result") or {}
                    is_error = bool(result.get("isError"))
                    digest_src = result
                recorder.event(
                    "mcp.tools.result",
                    {
                        "call_id": meta["call_id"],
                        "name": meta["name"],
                        "is_error": is_error,
                        "result_digest": digest_safe_payload(digest_src),
                    },
                )
            sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            proc.stdin.write(line + "\n")
            proc.stdin.flush()
            continue
        if req.get("method") == "tools/call":
            params = req.get("params") or {}
            name = str(params.get("name") or "")
            sealed = recorder.journal.read_meta().get("status") == "sealed"
            if deny is not None:
                denied = deny.check(name)
                if not denied.get("allowed"):
                    _soft_refuse(
                        recorder,
                        sealed=sealed,
                        req_id=req.get("id"),
                        name=name,
                        reason="tool_deny",
                        policy=denied,
                    )
                    continue
            if limiter is not None:
                decision = limiter.allow()
                if not decision.get("allowed"):
                    _soft_refuse(
                        recorder,
                        sealed=sealed,
                        req_id=req.get("id"),
                        name=name,
                        reason="rate_limit",
                        policy=decision,
                    )
                    continue
            call_id = uuid.uuid4().hex[:12]
            recorder.event(
                "mcp.tools.call",
                {
                    "call_id": call_id,
                    "name": name,
                    "arguments_digest": digest_safe_payload(params.get("arguments") or {}),
                },
            )
            if "id" in req:
                pending[req["id"]] = {"call_id": call_id, "name": name}
        proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
        proc.stdin.flush()
    try:
        proc.stdin.close()
    except OSError:
        pass
    proc.wait(timeout=30)
    return int(proc.returncode or 0)


def selftest() -> int:
    """initialize → tools/list (7 core) → blackbox_holes without Cursor."""
    import io
    import tempfile
    from contextlib import redirect_stdout

    global _PROFILE
    _PROFILE = "core"
    expected = set(CORE_TOOL_NAMES)
    lines = [
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "selftest", "version": "0"},
                },
            }
        )
        + "\n",
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}) + "\n",
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "blackbox_holes", "arguments": {}},
            }
        )
        + "\n",
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "blackbox_doctor", "arguments": {}},
            }
        )
        + "\n",
    ]
    with tempfile.TemporaryDirectory() as tmp:
        journal = SessionJournal.create(Path(tmp), label="selftest", agent="selftest")
        recorder = Recorder(journal)
        buf = io.StringIO()
        with redirect_stdout(buf):
            with mock_stdin("".join(lines)):
                serve_stub(recorder, profile="core")
        out_lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
    if len(out_lines) < 4:
        sys.stderr.write(f"selftest: expected >=4 replies, got {len(out_lines)}\n")
        return 1
    tools = json.loads(out_lines[1])["result"]["tools"]
    names = {t["name"] for t in tools}
    if names != expected:
        sys.stderr.write(f"selftest: tool mismatch {names} != {expected}\n")
        return 1
    holes = json.loads(out_lines[2])["result"]
    holes_body = json.loads(holes["content"][0]["text"])
    if holes_body.get("ready") is not False:
        sys.stderr.write("selftest: holes ready must be false\n")
        return 1
    gated = json.loads(out_lines[3])["result"]
    if not gated.get("isError"):
        sys.stderr.write("selftest: full-only tool must isError under core\n")
        return 1
    gate_body = json.loads(gated["content"][0]["text"])
    if "profile full" not in str(gate_body.get("error") or ""):
        sys.stderr.write(f"selftest: expected profile gate, got {gate_body}\n")
        return 1
    if len(CORE_TOOL_NAMES) != 7:
        sys.stderr.write(f"selftest: core count must be 7, got {len(CORE_TOOL_NAMES)}\n")
        return 1
    full_n = len(_all_tool_names())
    if full_n < 40:
        sys.stderr.write(f"selftest: full catalog unexpectedly small ({full_n})\n")
        return 1
    sys.stderr.write(
        f"dup-blackbox-mcp --selftest OK (core={len(expected)} full={full_n})\n"
    )
    return 0


class mock_stdin:
    """Context manager that replaces sys.stdin with a StringIO of lines."""

    def __init__(self, text: str) -> None:
        self._text = text
        self._old = None

    def __enter__(self):
        import io

        self._old = sys.stdin
        sys.stdin = io.StringIO(self._text)
        return self

    def __exit__(self, *exc):
        sys.stdin = self._old
        return False


def main(argv: list[str] | None = None) -> int:
    global _PROFILE
    ap = argparse.ArgumentParser(description="DUP BlackBox MCP shim (recorder)")
    ap.add_argument("--session", default="", help="Existing session directory")
    ap.add_argument("--sessions-dir", default="", help="Create session under this root")
    ap.add_argument("--label", default="mcp-shim")
    ap.add_argument(
        "--profile",
        choices=("core", "full"),
        default="core",
        help="Tool surface: core (7 happy-path tools, default) or full (all stub tools). "
        "Hidden tools refuse with isError.",
    )
    ap.add_argument(
        "--selftest",
        action="store_true",
        help="initialize + tools/list(core) + holes + profile-gate; exit without stdio loop",
    )
    ap.add_argument(
        "--policy",
        default="default",
        choices=["default", "strict", "off"],
        help="Soft rate-limit profile (default=120/min, strict=30/min, off=disabled)",
    )
    ap.add_argument(
        "--policy-file",
        default="",
        help="Structured policy YAML/JSON (dup.blackbox.policy/1); soft refuse only",
    )
    ap.add_argument(
        "--rate-limit",
        type=int,
        default=-1,
        help="Override soft max tools/call per window (0 disables; -1 = use --policy/--policy-file)",
    )
    ap.add_argument(
        "--rate-window",
        type=float,
        default=60.0,
        help="Rate-limit window seconds (default 60)",
    )
    ap.add_argument(
        "--deny-tool",
        action="append",
        default=[],
        help="Soft-deny tool name or fnmatch pattern (repeatable; never a hard ban)",
    )
    ap.add_argument("--upstream", nargs=argparse.REMAINDER, help="Upstream MCP command after --")
    args = ap.parse_args(argv)

    _PROFILE = args.profile

    if args.selftest:
        return selftest()

    if args.session:
        journal = SessionJournal.open(Path(args.session))
    else:
        root = Path(args.sessions_dir) if args.sessions_dir else Path.home() / ".dup-blackbox" / "sessions"
        journal = SessionJournal.create(root, label=args.label, agent="mcp-shim")
        sys.stderr.write(f"[dup-blackbox-mcp] session={journal.root}\n")

    recorder = Recorder(journal)
    try:
        limiter, deny, spec = resolve_runtime_policy(
            profile=args.policy,
            policy_file=Path(args.policy_file) if args.policy_file else None,
            rate_limit=int(args.rate_limit),
            rate_window=float(args.rate_window),
            deny_tools=args.deny_tool or [],
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"[dup-blackbox-mcp] policy error: {exc}\n")
        return 2
    sys.stderr.write(
        f"[dup-blackbox-mcp] tools_profile={_PROFILE} "
        f"tools={len(_active_tool_names())}/{len(_all_tool_names())} "
        f"policy source={spec.source} rate_profile={spec.profile} "
        f"deny={len(deny.patterns)} ready=false\n"
    )
    upstream = list(args.upstream or [])
    if upstream and upstream[0] == "--":
        upstream = upstream[1:]
    try:
        if upstream:
            return serve_upstream(recorder, upstream, limiter=limiter, deny=deny)
        return serve_stub(recorder, limiter=limiter, deny=deny, profile=_PROFILE)
    finally:
        meta = journal.read_meta()
        if meta.get("status") == "recording":
            journal.append("session.close", {"reason": "mcp-shim-exit"})
            meta["status"] = "closed"
            journal.write_meta(meta)


if __name__ == "__main__":
    raise SystemExit(main())
