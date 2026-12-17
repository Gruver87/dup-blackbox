# Changelog

## [0.2.79] - 2026-12-17

Target release: v0.2.79

Coverage receipt honesty (thread: integrity ≠ completeness):

- `pack` / `pack-verify` **fail-closed** if `hole_map.json` is absent (absent ≠ empty)
- Pack manifest carries `hole_map` coverage summary; verify returns `handoff.headline`
- Default pack-verify + report HTML show digests and hole map as peer loud cards
- Sealed ≠ complete stays in the default human handoff surface

## [0.2.78] - 2026-12-15

Target release: v0.2.78

Product README + MCP core surface:

- Default `--profile core` exposes **7** tools: `blackbox_init`, `blackbox_tool`,
  `blackbox_close`, `blackbox_seal`, `blackbox_holes`, `blackbox_verify`, `blackbox_pack`.
- `--profile full` keeps the full stub catalog (~49); full-only `tools/call` returns
  `isError` with an explicit restart hint (no silent no-op).
- `dup-blackbox-mcp --selftest` checks core list + holes + profile gate.
- README rewritten as a product page (install / quickstart / MCP / CLI); honesty detail
  moved to [`docs/MCP.md`](docs/MCP.md) / CLI map.

## [0.2.77] - 2026-12-13

Target release: v0.2.77

Honesty Console kit (same pulpit approach as Faultline — not PASS / not soak):

- Visible sessions path + **Open…** native folder dialog (browser cannot supply `D:\`).
- Chrome: RU/EN/ES/PT/DE, dark/light/system, regular/compact, world clocks.
- Loopback `Host` + CSRF `X-BlackBox-Token` on POST.
- Scratch map (`~/.dup-blackbox`) — never `D:\DUP_Projects`.
- How-to: `docs/CONSOLE.md`.

Tagged at `e2bd21b`, published to PyPI (`dup-blackbox==0.2.77`) via OIDC Trusted
Publishing on `publish.yml` (run `49160503057`). CI tip green earlier (`49159575805`).
Not PASS / not soak.

## [0.2.76] - 2026-12-13

Target release: v0.2.76

- **MCP TDQS** — Presenter-style rewrite of all `TOOL_SPECS` descriptions in
  `mcp_tdqs.py` (front-loaded verb+scope, explicit sibling routing, `{ok,...}`
  return shape). Glama hygiene / docs only — behavior unchanged. Not PASS / not soak.

## [0.2.75] - 2026-12-13

Target release: v0.2.75

- **MCP TDQS polish** — longer when/when-not + sibling routing for weaker tools
  (`blackbox_tools`, `blackbox_notes`, `blackbox_redact`, `blackbox_report`,
  `blackbox_policy`). Glama TDQS hygiene only — behavior unchanged. Not PASS / not soak.

## [0.2.74] - 2026-12-13

Target release: v0.2.74

Packaging / UX parity with ProofPack (distribution only — not PASS / not soak):

- README: compact **Try it (3 commands)**, **What you get** table, badges (PyPI + Release).
- Full CLI moved to [`docs/CLI_MAP.md`](docs/CLI_MAP.md); MCP/PyPI/Release Honesty docs.
- Recipient browser HTML: `verify_offline.html` inside `.bbpack.zip` + sibling via
  `blackbox pack-html` (Web Crypto SHA-256 only — never full seal verify / never PASS).
- Container + registry: `Dockerfile`, `glama.json`, `server.json`.
- Meta: `CONTRIBUTING.md`, `SECURITY.md`, `CITATION.cff`.
- Tag `v*` → `.github/workflows/publish.yml` (build, Release Honesty OIDC attest, PyPI;
  workflow filename matches existing Trusted Publisher).
- CLI: `blackbox release-honesty dist`. Examples: uvx Cursor MCP entry.
- Tests: `test_pack_html.py`, `test_release_honesty.py`; pack embeds recipient HTML.

Tagged at `4eb39f9`, published to PyPI (`dup-blackbox==0.2.74`) via OIDC Trusted
Publishing on `publish.yml` (run `49030969010`). CI `49030960865` green.
Not PASS / not soak.

## [0.2.73] - 2026-12-12

Target release: v0.2.73

Audit harden (recorder honesty — not PASS / not soak):

- MCP stub: catch `BlackBoxError` after seal so mutating tools JSON-refuse instead of killing stdio.
- Upstream proxy: JSON-RPC `error` closes the pending call pair (`is_error=true`).
- Hole map: `capture_continuity` stays **unavailable** when no `capture.gap` (absence ≠ satisfied).
- Console: Tool `call_id` + `is_error` + phase; ProofPack toast/`pp=` chip say **dry-run**; Delete confirm.
- CLI: `session-delete --confirm`; README lists 49 tools + delete path.
- Tests: post-seal claim, upstream error pair, gap unavailable, console UX markers.

## [0.2.72] - 2026-12-12

Target release: v0.2.72

Console UX (loopback UI — not PASS / not soak):

- Built-in **EN/RU** toggle (`localStorage`, `translate=no` to avoid Chrome mangling).
- **Help** panel with short click path; toolbar grouped Session / Look / Service.
- Banner updates on empty / pick / selected; clicked buttons **flash**; longer toast.
- Hole-map hint: rails = residual holes, not a grade. Test: `tests/test_console_ux.py`.

## [0.2.71] - 2026-12-12

Target release: v0.2.71

TDQS / Glama tool-definition hygiene (not PASS / not soak):

- `mcp_tdqs.py`: long purpose+when/when-not descriptions, MCP annotations
  (`readOnlyHint` / `destructiveHint` / `idempotentHint` / `openWorldHint`),
  per-parameter prose, sibling routing for overlapping inventory tools.
- `mcp_shim._stub_tools()` now returns `enrich_tools(...)` so `tools/list`,
  doctor catalog, and `blackbox_tools` export all carry the enriched defs.
- Gate: `hygiene_errors()` + `tests/test_mcp_tdqs.py` (49 tools, min desc length,
  annotations, param descriptions, sibling names in prose).
- Operator must re-scan on Glama after PyPI/GitHub tip picks up v0.2.71 — scores
  were low because prior short/tautological stubs failed Purpose/Usage/Parameter axes.

## [0.2.70] - 2026-12-12

Target release: v0.2.70

- PyPI metadata: author email → valid noreply (reject `*.local`); Trusted Publisher OIDC live.
- First PyPI upload path via `publish.yml` + `PYPI_TRUSTED_PUBLISHER=true`.

## [0.2.69] - 2026-12-12

Target release: v0.2.69

Assets / honesty:

- README hero card `docs/media/card-dup-blackbox.png` (Grok) + Glama card/score badge order.
- ROADMAP: own Presenter `dup_11_*` HD plates + emblem on disk; Tripo GLB still needs
  interactive egress APPROVE; media tag after Media QA. PyPI Trusted Publisher still blocked.

## [0.2.68] - 2026-12-12

Target release: v0.2.68

Honesty close-out (docs only — tip inventory saturated):

- ROADMAP: tip wave marked CLOSED; two outside-tip items moved to Blocked with exact exit criteria
  (Presenter HD plates; PyPI Trusted Publisher first publish).
- No new recorder surface. Not PASS / not soak / not PyPI live.

## [0.2.67] - 2026-12-12

Target release: v0.2.67

Batch (single ship):

- `search` / MCP `blackbox_search` / console Search — substring over kind+payload (on-demand).
- Empty query refused; pack/exports_index include search.json/html when written.

## [0.2.66] - 2026-12-12

Target release: v0.2.66

Batch (single ship):

- `latency` / MCP `blackbox_latency` / console Latency — call→result wall-clock deltas (≠ soak).
- Seal exports latency + median; toast shows lat_med.

## [0.2.65] - 2026-12-12

Target release: v0.2.65

Batch (single ship):

- `dupes` / MCP `blackbox_dupes` / console Dupes — reused call_id inventory (complements pairs counts).
- Seal exports dupes + dupes_count; toast shows dupes.

## [0.2.64] - 2026-12-12

Target release: v0.2.64

Batch (single ship):

- `find` / MCP `blackbox_find` / console Find — lookup by call_id + pair_status (on-demand; no seal auto-export).
- Empty call_id refused; pack/exports_index include find.json/html when written.

## [0.2.63] - 2026-12-12

Target release: v0.2.63

Batch (single ship):

- `span` / MCP `blackbox_span` / console Span — first→last event wall-clock inventory.
- Seal exports span + events/duration; toast shows span_s (≠ soak claim).

## [0.2.62] - 2026-12-12

Target release: v0.2.62

Batch (single ship):

- `tags` / MCP `blackbox_tags` / console Tags — operator.note tag histogram (incl. untagged).
- Seal exports tags + distinct_tags; doctor --deep aggregates distinct_tags.

## [0.2.61] - 2026-12-12

Target release: v0.2.61

Batch (single ship):

- `invoked` / MCP `blackbox_invoked` / console Invoked — mcp.tools.* name histogram (≠ stub `tools`).
- Seal exports invoked + distinct_tools; doctor --deep; exports_index keeps numeric fields in counts.

## [0.2.60] - 2026-12-12

Target release: v0.2.60

Batch (single ship):

- `failures` / MCP `blackbox_failures` / console Failures — tool is_error + `*.error` kinds.
- Seal exports failures + count; doctor --deep aggregates failures; toast shows count.

## [0.2.59] - 2026-12-12

Target release: v0.2.59

Batch (single ship):

- `pairs` / MCP `blackbox_pairs` / console Pairs — mcp.tools.call/result by call_id.
- Seal exports pairs + unmatched/orphan counts; console Seal toast shows unmatched.

## [0.2.58] - 2026-12-12

Target release: v0.2.58

Batch (single ship):

- `recent` / MCP `blackbox_recent` / console Recent — last N events; seal exports recent (limit 50).
- Doctor shallow reports stub `tools` count; console Doctor respects deep checkbox.

## [0.2.57] - 2026-12-12

Target release: v0.2.57

Batch (single ship):

- `kinds` / MCP `blackbox_kinds` / console Kinds — event-kind histogram; seal exports kinds.
- Console checkbox skips ProofPack dry-run on Seal/Close+Seal; toast shows pp=skip|ok|refuse.
- `doctor --deep` aggregates events/notes/gaps/claims across sessions.

## [0.2.56] - 2026-12-12

Target release: v0.2.56

Batch (single ship):

- `summary` / MCP `blackbox_summary` / console Summary — shallow counts (≠ PASS).
- `exports` / MCP `blackbox_exports` / console Exports — scan on-disk inspection files, no reseal.
- `seal --skip-proofpack` (+ close/MCP/console) skips soft sibling dry-run; seal still writes summary.

## [0.2.55] - 2026-12-12

Target release: v0.2.55

Batch (single ship):

- `claims` / MCP `blackbox_claims` / console Claims — list/export `claim.assert` (speech ≠ PASS).
- Seal exports claims + soft ProofPack dry-run bridge note (missing sibling ≠ seal fail).
- `exports_index.json`/`html` maps post-seal inspection files; pack may include claims/index.

## [0.2.54] - 2026-12-12

Target release: v0.2.54

- `gaps` / MCP `blackbox_gaps` / console Gaps — list/export `capture.gap` (inventory ≠ PASS).
- Seal exports `gaps.json`/`html` + `gaps_count`; pack may include gaps files.

## [0.2.53] - 2026-12-12

Target release: v0.2.53

- Seal also writes `notes.json`/`html` and reports `notes_count` in `exports`.
- Console Seal/Close toast shows notes count.

## [0.2.52] - 2026-12-12

Target release: v0.2.52

- `notes` / MCP `blackbox_notes` / console Notes — list/export `operator.note` (annotation ≠ PASS).
- Pack may include `notes.json`/`html`.

## [0.2.51] - 2026-12-12

Target release: v0.2.51

- Seal also writes `timeline.json`/`html` (observation order — not readiness).
- Console Close/Close+Seal(+Pack) toast shows status / `verify_ok` / pack path.

## [0.2.50] - 2026-12-12

Target release: v0.2.50

- Seal also writes `cassette.json`/`html` (JSON importable; HTML inspection-only).
- Console Seal/Seal+Pack toast shows `verify_ok` + pack path.

## [0.2.49] - 2026-12-12

Target release: v0.2.49

- Seal also writes `verify.html`/`json`; `exports` surfaced in CLI/MCP seal JSON.
- `write_report` sets `written` (alias of `path`) for export parity.

## [0.2.48] - 2026-12-12

Target release: v0.2.48

- Seal also writes `manifest.html`, `report.html`/`json` beside session (inspection only).
- START_HERE notes seal exports + `health`.

## [0.2.47] - 2026-12-12

Target release: v0.2.47

- Seal writes inspection exports: `hole_map.html`, `readiness.html`/`json` (not seal assets).
- Console Init label/agent + Prune `older_than_days` inputs.

## [0.2.46] - 2026-12-12

Target release: v0.2.46

- `health` / MCP `blackbox_health` / console Health — liveness + shallow counts (≠ doctor).
- Console note tag, policy profile, sessions status filter.

## [0.2.45] - 2026-12-12

Target release: v0.2.45

- `pack-list` / MCP `blackbox_pack_list` / console Pack-list — manifest inventory, no digest check.
- Listing ≠ pack-verify / ≠ PASS.

## [0.2.44] - 2026-12-12

Target release: v0.2.44

- MCP `blackbox_event` / `blackbox_tool` + console Event/Tool (CLI parity).
- Shared `record` helpers; tool digests stay redacted.

## [0.2.43] - 2026-12-12

Target release: v0.2.43

- `redact` CLI / MCP `blackbox_redact` / console Redact — secret-key preview + digest (≠ PASS).
- Does not store original secrets; HTML/JSON report only shows `[REDACTED]` shape.

## [0.2.42] - 2026-12-12

Target release: v0.2.42

- ProofPack bridge `--html/--out` (CLI/MCP/console); packs may include `proofpack_bridge.html`.
- Console Timeline/Watch filter inputs (kind / since_seq / limit).

## [0.2.41] - 2026-12-12

Target release: v0.2.41

- `index --html/--out`; MCP `blackbox_index` html/out; console Index → HTML.
- Console **Seal+Pack** button.

## [0.2.40] - 2026-12-12

Target release: v0.2.40

- Console **Tools** HTML catalog (`/api/tools`); **Close+Seal+Pack** button.
- `/api/seal` optional `pack` (MCP/CLI parity).

## [0.2.39] - 2026-12-12

Target release: v0.2.39

- Console **Policy** / **Lint** HTML reports; **ProofPack** dry-run (soft refuse).
- MCP `blackbox_proofpack`; packs may include `watch.*` + `proofpack_bridge.json`.

## [0.2.38] - 2026-12-12

Target release: v0.2.38

- `watch --html` / `--out` — finite snapshot (`--once` or `--max-events` required).
- MCP `blackbox_watch` + console **Watch** button (once backlog HTML).

## [0.2.37] - 2026-12-12

Target release: v0.2.37

- MCP `blackbox_init` — sibling session; active recorder unchanged.
- Console **Query** writes `query.html` (inspection only).

## [0.2.36] - 2026-12-12

Target release: v0.2.36

- Console **Init** — create recording session (`/api/init`).
- Console **Diff** — ReplayDiff HTML vs other session path (`/api/diff`).

## [0.2.35] - 2026-12-12

Target release: v0.2.35

- MCP `blackbox_cassette_import` — JSON only; HTML cassette refused.
- Console **Cassette-import**; `import_cassette` fail-closed on `.html`.

## [0.2.34] - 2026-12-12

Target release: v0.2.34

- MCP `blackbox_unpack` — extract `.bbpack.zip` (inspection only).
- Console pack path + **Pack-verify** / **Unpack** (`/api/pack-verify`, `/api/unpack`).

## [0.2.33] - 2026-12-12

Target release: v0.2.33

- MCP `blackbox_close` — optional `seal`/`pack` (pack requires seal).
- Console **Close+Seal** + `/api/close` body `seal`/`pack` (pack-without-seal refused).

## [0.2.32] - 2026-12-12

Target release: v0.2.32

- MCP `blackbox_prune` — dry-run plan only (`confirm` refused); optional html/out.
- Console **Prune** button — dry-run HTML plan (`/api/prune`); delete refused.

## [0.2.31] - 2026-12-12

Target release: v0.2.31

- MCP `blackbox_lint` / `blackbox_tools` — honesty lint + stub catalog (optional html/out).
- Console **Sessions** button — deep HTML inventory export (`/api/sessions` POST).

## [0.2.30] - 2026-12-12

Target release: v0.2.30

- MCP `blackbox_report` optional `html`/`out` write (parity with CLI/console).
- MCP `blackbox_cassette` — cassette export (JSON importable / HTML inspection-only).

## [0.2.29] - 2026-12-12

Target release: v0.2.29

- Console `/api/doctor` + **Doctor** button (deep HTML inventory).
- `cassette-export --html` — inspection HTML (JSON remains importable); packs may include `cassette.html`.

## [0.2.28] - 2026-12-12

Target release: v0.2.28

- `tools --html` / `--out` — MCP stub catalog (`dup.blackbox.tools/1`).
- `query --html` / `--out` — index query report (`dup.blackbox.query/1`); MCP write path.

## [0.2.27] - 2026-12-12

Target release: v0.2.27

- `policy --html` / `--out` — resolved soft-policy report; MCP write path.
- `lint --html` / `--out` — honesty lint report (`dup.blackbox.lint/1`).

## [0.2.26] - 2026-12-12

Target release: v0.2.26

- `prune --html` / `--out` — dry-run prune plan export (`dup.blackbox.prune/1`).
- Refuses `--html/--out` combined with `--confirm` (plan only).

## [0.2.25] - 2026-12-12

Target release: v0.2.25

- `pack-verify --html` / `--out` — offline zip digest report (`dup.blackbox.pack_verify/1`).
- MCP `blackbox_pack_verify` write path.

## [0.2.24] - 2026-12-12

Target release: v0.2.24

- `verify --html` / `--out` — verify report JSON/HTML (`dup.blackbox.verify/1`).
- MCP + console write; packs may include `verify.json` / `verify.html`.

## [0.2.23] - 2026-12-12

Target release: v0.2.23

- `doctor --html` / `--out` — inventory JSON/HTML (`dup.blackbox.doctor/1`).
- MCP `blackbox_doctor` write path. Inventory only — not PASS.

## [0.2.22] - 2026-12-12

Target release: v0.2.22

- `readiness --html` / `--out` — always-false readiness snapshot (`dup.blackbox.readiness/1`).
- MCP + console write path; packs may include `readiness.json` / `readiness.html`.

## [0.2.21] - 2026-12-12

Target release: v0.2.21

- `manifest --html` / `--out` — inventory HTML export; MCP write path; packs may include `manifest.html`.
- Console `/api/holes` + **Holes** button; Manifest button writes HTML.

## [0.2.20] - 2026-12-12

Target release: v0.2.20

- `holes --html` / `--out` — hole map JSON/HTML export (`dup.blackbox.hole_map/1`).
- MCP `blackbox_holes` write path; packs may include `hole_map.html`.

## [0.2.19] - 2026-12-12

Target release: v0.2.19

- `sessions --html` / `--out` — inventory JSON/HTML export (`dup.blackbox.sessions/1`).
- MCP `blackbox_sessions` write path.

## [0.2.18] - 2026-12-12

Target release: v0.2.18

- `diff --html` / `--out` — ReplayDiff JSON/HTML export (`dup.blackbox.diff/1`).
- MCP `blackbox_diff` write path; packs may include `replay_diff.json` / `replay_diff.html`.

## [0.2.17] - 2026-12-12

Target release: v0.2.17

- Console `/api/timeline` + **Timeline** button — write `timeline.html` / `timeline.json` (same filters as CLI).
- Observation only — not PASS / not soak.

## [0.2.16] - 2026-12-12

Target release: v0.2.16

- `timeline --html` / `--out` — JSON or HTML export (`dup.blackbox.timeline/1`).
- MCP `blackbox_timeline` write path; packs may include `timeline.json` / `timeline.html`.

## [0.2.15] - 2026-12-12

Target release: v0.2.15

- `seal --pack` / `close --seal --pack` (+ `--pack-out`) one-shot zip after seal.
- MCP `blackbox_seal` accepts `pack` / `pack_out`.

## [0.2.14] - 2026-12-12

Target release: v0.2.14

- `watch --kind` / `--since-seq` — filtered live tail (same semantics as timeline).
- `--max-events` counts matched rows only.

## [0.2.13] - 2026-12-12

Target release: v0.2.13

- `seal` auto-writes `manifest.json` (inventory beside seal; not a seal asset).
- `close --seal` (+ optional `--reindex`) one-shot close+seal.

## [0.2.12] - 2026-12-12

Target release: v0.2.12

- Fix redact test false-positive when short secret substring appears in event_hash hex.

## [0.2.11] - 2026-12-12

Target release: v0.2.11

- `timeline --kind` / `--limit` / `--since-seq` — filtered event listing.
- MCP `blackbox_timeline`.

## [0.2.10] - 2026-12-12

Target release: v0.2.10

- `sessions --deep` / `--status` / `--limit` — enriched local inventory.
- MCP `blackbox_sessions`; console list shows sealed flag.

## [0.2.9] - 2026-12-12

Target release: v0.2.9

- `note` — `operator.note` annotations (same PASS/soak vocabulary refuse as claims).
- MCP `blackbox_note`; console Note field.

## [0.2.8] - 2026-12-12

Target release: v0.2.8

- `pack-verify` — offline `.bbpack.zip` digest check (no unpack).
- MCP `blackbox_pack_verify`; packs may include `manifest.json`.

## [0.2.7] - 2026-12-12

Target release: v0.2.7

- `manifest` — compact session inventory (`dup.blackbox.manifest/1`).
- MCP `blackbox_manifest`; console Manifest button; version label from `/api/health`.

## [0.2.6] - 2026-12-12

Target release: v0.2.6

- MCP `blackbox_policy` — resolve profile / policy file (inspection only).
- Publish workflow: Trusted Publisher OIDC (`PYPI_TRUSTED_PUBLISHER=true`) +
  token path that skips cleanly when unset (no red theatre on empty secret).

## [0.2.5] - 2026-12-12

Target release: v0.2.5

- Presenter sibling cinema decks linked (`dup-blackbox-cinema-{en,ru}` JSON).
- HD emblem plates / media release still pending — not claimed. Deck ≠ PASS.

## [0.2.4] - 2026-12-12

Target release: v0.2.4

- Structured soft-policy files (`dup.blackbox.policy/1`) — YAML subset or JSON.
- MCP `--policy-file`; CLI `blackbox policy` validate/resolve (ready always false).
- Examples: `examples/policy.strict.yaml`, `examples/policy.lab.json`.

## [0.2.3] - 2026-12-12

Target release: v0.2.3

- MCP `--deny-tool` patterns (soft refuse / `policy.refuse`, never hard ban).
- `watch` — tail `events.jsonl` (`--once` for backlog).
- MCP `blackbox_seal` auto-upserts SQLite index after seal.

## [0.2.2] - 2026-12-12

Target release: v0.2.2

- MCP `--policy default|strict|off` (soft rate-limit presets).
- `blackbox_index` defaults to session upsert (`mode=rebuild` for full scan).
- Optional PyPI publish workflow (skips upload when token unset).

## [0.2.1] - 2026-12-12

Target release: v0.2.1

- `index --session` — incremental SQLite upsert (seal `--reindex` uses upsert).
- CI package build check; `examples/demo_session.ps1`.

## [0.2.0] - 2026-12-12

Target release: v0.2.0

- Stable MCP stub tool surface (`blackbox tools`); see `docs/ROADMAP.md`.
- Secret-like key redaction before argument/result digests (MCP + CLI `tool`).
- Minor: version bump marks the recorder feature set for local ops — still not PASS.

## [0.1.9] - 2026-12-12

Target release: v0.1.9

- `doctor --deep` — local sessions/index inventory (broken chains listed; ≠ PASS).
- `examples/cursor-mcp.json` — Cursor MCP entry sample.
- MCP `blackbox_pack`; console Pack button.

## [0.1.8] - 2026-12-12

Target release: v0.1.8

- `pack` / `unpack` — sealed session zip artifact (`dup.blackbox.pack/1`).
- `prune` — dry-run by default; `--confirm` required to delete; sealed skipped unless `--include-sealed`.

## [0.1.7] - 2026-12-12

Target release: v0.1.7

- `report --html` — operator HTML summary with honesty banner.
- MCP soft rate-limit (`--rate-limit` / `--rate-window`) → `policy.refuse` (not a hard ban).
- Console Report button; Glama badges on README.

## [0.1.6] - 2026-12-12

Target release: v0.1.6

- `report` — operator session summary JSON (`dup.blackbox.report/1`).
- `seal --reindex` — optional SQLite cache rebuild after seal.
- MCP: `blackbox_report`, `blackbox_diff`. Ready always false.

## [0.1.5] - 2026-12-12

Target release: v0.1.5

- `gap` — record `capture.gap` (unobserved interval; continuity contradicted).
- Readiness reports `capture_gaps`; console + MCP: gap / index / query.
- Index ≠ seal authenticity; ready always false.

## [0.1.4] - 2026-12-12

Target release: v0.1.4

- `index` / `query` — rebuildable SQLite cache over JSONL (kind/tool/call_id).
- Index is never authoritative for seal/verify; ready always false.

## [0.1.3] - 2026-12-12

Target release: v0.1.3

- CI honesty lint gate on README/CHANGELOG/docs.
- MCP stub tools: `blackbox_readiness`, `blackbox_claim`, `blackbox_seal`, `blackbox_verify`.
- Fail-closed: refuse journal append after seal; MCP seal pairs call/result before freeze.
- Sibling link on `dup-agent-roomba` README.

## [0.1.2] - 2026-12-12

Target release: v0.1.2

- `diff` — structural ReplayDiff of two sessions (kinds / tool digests / tip); identical ≠ PASS.
- `lint` — honesty vocabulary scanner for markdown/text (bans PASS/soak theatre).
- Console: readiness panel, claim.assert, cassette export.

## [0.1.1] - 2026-12-12

Target release: v0.1.1

- `claim` / `readiness` — banned PASS/soak vocabulary; readiness always `ready=false`.
- `sessions`, `cassette-export` / `cassette-import` (inspection only, not live MCP replay).
- Optional ProofPack sibling bridge (`blackbox proofpack`); MCP stub shim tests.

## [0.1.0] - 2026-12-12

Target release: v0.1.0

- Initial public v0: hash-chained session journal, hole map, seal/verify, CLI, loopback console, MCP recorder shim.
- Honesty: seal/verify ≠ PASS / ≠ soak / ≠ authentic; `ready` always false.
