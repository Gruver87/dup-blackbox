# DUP BlackBox roadmap

Honesty first: nothing here is PASS / soak / authentic / mainnet-ready.

## Shipped (v0.2.x surface)

- Hash-chained JSONL journal, seal/verify, hole map
- Claim gate + readiness always `ready=false`
- Cassette export/import (inspection only)
- ReplayDiff, honesty lint (CI), SQLite query index
- `capture.gap`, report JSON/HTML, soft MCP rate-limit
- pack/unpack, prune (dry-run default), doctor --deep
- Cursor MCP example, secret-key redaction before digests
- Stable MCP stub tool list via `blackbox tools`
- Incremental SQLite upsert (`index --session`); CI sdist/wheel build check
- MCP policy profiles (`default|strict|off`); optional PyPI publish workflow (token-gated)
- Per-tool soft deny (`--deny-tool`); `watch` tail; seal auto-upserts index
- Structured policy files (`dup.blackbox.policy/1` YAML/JSON); `--policy-file`; `blackbox policy`
- Presenter cinema decks (sibling JSON EN/RU; HD plates blocked — see Blocked)
- MCP `blackbox_policy`; publish workflow OIDC-ready + clean token skip
- `manifest` inventory (`dup.blackbox.manifest/1`); MCP + console surfaces
- `pack-verify` offline zip digest check; MCP `blackbox_pack_verify`
- `operator.note` annotations (`blackbox note` / MCP / console)
- Enriched `sessions` list (`--deep`/`--status`); MCP `blackbox_sessions`
- Filtered `timeline` (`--kind`/`--limit`/`--since-seq`); MCP `blackbox_timeline`
- Redact test hardened against hex substring false positives
- Seal auto-writes `manifest.json`; `close --seal` one-shot
- `watch --kind` / `--since-seq` filtered tail
- `seal --pack` / `close --seal --pack` one-shot zip
- `timeline --html` / `--out` export
- Console Timeline export (`/api/timeline`)
- `diff --html` / `--out` ReplayDiff export
- `sessions --html` / `--out` inventory export
- `holes --html` / `--out` hole map export
- `manifest --html` / `--out`; console Holes + Manifest HTML write
- `readiness --html` / `--out` (always ready=false)
- `doctor --html` / `--out` inventory export
- `verify --html` / `--out` digest report export
- `pack-verify --html` / `--out` offline zip digest report
- `prune --html` / `--out` dry-run plan export
- `policy` / `lint --html` / `--out` inspection reports
- `tools` / `query --html` / `--out` catalog + index reports
- Console Doctor; `cassette-export --html` (inspection-only)
- MCP `blackbox_report` html/out; MCP `blackbox_cassette`
- MCP `blackbox_lint` / `blackbox_tools`; console Sessions HTML export
- MCP `blackbox_prune` + console Prune (dry-run plan only)
- MCP `blackbox_close` + console Close+Seal (optional pack)
- MCP `blackbox_unpack` + console Pack-verify / Unpack
- MCP `blackbox_cassette_import` + console Cassette-import (HTML refused)
- Console Init + Diff (ReplayDiff HTML vs other session)
- MCP `blackbox_init` (sibling; recorder unchanged); console Query → HTML
- `watch --html/--out` finite snapshot; MCP `blackbox_watch`; console Watch
- Console Policy/Lint/ProofPack; MCP `blackbox_proofpack` (soft sibling)
- Console Tools HTML; Close+Seal+Pack; `/api/seal` optional pack
- `index --html/--out`; MCP/console Index HTML; console Seal+Pack
- ProofPack bridge HTML; pack `proofpack_bridge.html`; console Timeline/Watch filters
- `redact` / MCP `blackbox_redact` / console Redact preview (no secret storage)
- MCP `blackbox_event` / `blackbox_tool` + console Event/Tool (CLI parity)
- `pack-list` / MCP `blackbox_pack_list` / console Pack-list (inventory ≠ verify)
- `health` / MCP `blackbox_health`; console note tag / policy profile / sessions filter
- Seal post-exports holes/readiness HTML; console Init label/agent + Prune days
- Seal also exports manifest.html + report.html/json (inspection only)
- Seal also exports verify.html/json; CLI/MCP seal returns `exports`
- Seal also exports cassette.json/html; console Seal toast shows verify_ok
- Seal also exports timeline.json/html; console Close toast shows status/verify_ok
- `notes` / MCP `blackbox_notes` / console Notes list-export (annotation ≠ PASS)
- Seal also exports notes.json/html + notes_count; console toast shows count
- `gaps` / MCP `blackbox_gaps` / console Gaps; seal exports gaps + gaps_count
- Batch: claims list/export; seal claims + soft ProofPack dry-run; exports_index
- Batch: summary + exports scan (no reseal) + seal --skip-proofpack
- Batch: kinds histogram; console skip-ProofPack checkbox; doctor deep aggregates
- Batch: recent window; doctor tools count; console doctor deep checkbox
- Batch: tool call/result pairs inventory (unmatched/orphan capture gaps)
- Batch: failures inventory (tool is_error + *.error); doctor deep failures
- Batch: invoked tool-name histogram; exports_index numeric counts fix
- Batch: operator.note tag histogram (tags)
- Batch: session event time span (first→last; ≠ soak)
- Batch: find by call_id (pair_status lookup; on-demand)
- Batch: dupes reused call_id inventory
- Batch: call→result latency inventory (≠ soak)
- Batch: search kind+payload substring (on-demand)

## Tip inventory — CLOSED (saturated at v0.2.67+)

Recorder CLI / MCP / console / seal-export surface for the tip wave is done.
No further tip batches unless a new defect or explicit new surface is ordered.

## Blocked (operator action — not closable from tip alone)

### 1) Presenter BlackBox HD emblem plates + media release

- Decks JSON exist (`dup-blackbox-cinema-{en,ru}`); `cinema_clip` refused until plates exist.
- Need BlackBox-own HD emblem orbits (do **not** borrow `dup_09_*` ProofPack / Roomba plates).
- Exit: plates on disk under Presenter `public/cinema/` → Media QA `hard_fails=0` → media release tag.
- Blocker: paid Imagine / local plate generation needs an **explicit** operator ask («жги Imagine» or approved free Remotion path).

### 2) PyPI Trusted Publisher first publish

- Workflow OIDC-ready (`.github/workflows/publish.yml`); package **not** on PyPI yet (`pip index` → no match).
- Repo Actions variables empty; `PYPI_TRUSTED_PUBLISHER` unset (correct — do not flip without PyPI.org row).
- Exit (org owner):
  1. Create PyPI project `dup-blackbox` Trusted Publisher → `Gruver87/dup-blackbox` / workflow `publish.yml` / environment (if any).
  2. Set GitHub Actions variable `PYPI_TRUSTED_PUBLISHER=true`.
  3. Tag/release → watch Publish upload (not PASS theatre).

## Explicit non-goals

- Unified MCP gateway / catalog merge with Presenter/ProofPack/Roomba
- Certifying agent missions as ready
- C2PA / media provenance theatre (out of scope)
- L1 / audit-required chain work
