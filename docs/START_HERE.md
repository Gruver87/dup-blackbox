# START HERE — DUP BlackBox

Local flight recorder for agent / MCP runs. **No cloud keys required.**

## 60 seconds

```bash
pip install -e ".[dev]"
blackbox doctor
blackbox doctor --deep
blackbox init --label demo
# copy the printed session path, then:
blackbox tool --session <path> --phase call --name demo --call-id c1
blackbox tool --session <path> --phase result --name demo --call-id c1 --result "{\"ok\":true}"
blackbox close --session <path>
blackbox holes --session <path>
blackbox seal --session <path>
# seal also writes inspection exports (not seal assets):
#   hole_map.html, readiness.html/json, manifest.html, report.html/json,
#   verify.html/json, cassette.json/html (JSON importable; HTML not),
#   timeline.json/html (observation order — not readiness),
#   notes.json/html (annotation inventory only),
#   gaps.json/html (capture.gap inventory — continuity contradicted),
#   claims.json/html, exports_index.json/html, proofpack_bridge.* (soft dry-run)
blackbox verify --session <path>
blackbox manifest --session <path>   # inventory only — ≠ PASS
blackbox health                      # liveness + shallow counts — ≠ doctor --deep
blackbox notes --session <path>      # list operator.note — annotation ≠ PASS
blackbox gaps --session <path>       # list capture.gap — continuity contradicted ≠ PASS
blackbox claims --session <path>     # list claim.assert — speech ≠ verification / ≠ PASS
blackbox summary --session <path>    # shallow counts — ≠ PASS
blackbox kinds --session <path>      # event-kind histogram — ≠ PASS
blackbox recent --session <path>     # last N events — ≠ PASS
blackbox pairs --session <path>      # tool call/result pairing — unmatched ≠ PASS
blackbox failures --session <path>   # tool is_error + *.error — observation ≠ PASS
blackbox invoked --session <path>   # mcp.tools.* name histogram — ≠ stub tools / ≠ PASS
blackbox tags --session <path>       # operator.note tag histogram — annotation ≠ PASS
blackbox span --session <path>       # first→last event wall-clock — ≠ PASS / ≠ soak
blackbox find --session <path> --call-id <id>  # lookup + pair_status — ≠ PASS
blackbox dupes --session <path>      # reused call_id inventory — ≠ PASS
blackbox latency --session <path>    # call→result deltas — ≠ PASS / ≠ soak
blackbox search --session <path> --query <text>  # kind+payload substring — ≠ PASS
blackbox exports --session <path>    # scan inspection files → exports_index (no reseal)
blackbox seal --session <path> --skip-proofpack   # skip soft ProofPack dry-run
blackbox doctor --deep               # inventory + notes/gaps/claims aggregates — ≠ PASS
```

Console (loopback only):

```bash
blackbox ui
# http://127.0.0.1:8765/
```

How-to: [`docs/CONSOLE.md`](CONSOLE.md) (Open path, RU/EN/ES/PT/DE, theme, clocks).

## Honesty

- Seal / verify / hole map **≠ PASS** / **≠ soak** / **≠ authentic**
- `ready` is always false in machine outputs
- Sibling tools (Presenter, ProofPack, Roomba) stay separate MCP servers

## MCP shim

```bash
dup-blackbox-mcp
dup-blackbox-mcp --policy-file examples/policy.strict.yaml
# or proxy an upstream:
dup-blackbox-mcp --upstream -- python path/to/other_mcp.py
blackbox policy --file examples/policy.strict.yaml   # validate only — ≠ PASS
```

## Optional ProofPack

```bash
blackbox seal --session <path>
blackbox proofpack --session <path>   # needs dup-proofpack on PATH
```

Refuse if ProofPack missing — BlackBox itself still works.

## ReplayDiff + honesty lint

```bash
blackbox diff --left <sessionA> --right <sessionB>
blackbox lint README.md docs   # ok=true means no banned vocabulary — not product PASS
```

## Capture gaps

```bash
blackbox gap --session <path> --reason "upstream MCP restart"
blackbox holes --session <path>   # capture_continuity → contradicted
```

## Report

```bash
blackbox report --session <path>
blackbox report --session <path> --out report.json
blackbox report --session <path> --html
```

Operator summary only — not PASS / not readiness.

## Watch

```bash
blackbox watch --session <path> --once
blackbox watch --session <path> --poll 0.5
```

## Pack / prune

```bash
blackbox pack --session <path>                 # requires seal+verify
blackbox unpack --pack sess.bbpack.zip
blackbox prune --older-than-days 30            # dry-run (default)
# blackbox prune --older-than-days 30 --confirm
```

Pack/unpack are inspection artifacts — not live MCP replay.

## SQLite query index (optional)

```bash
blackbox index                 # rebuild ~/.dup-blackbox/sessions/index.sqlite3
blackbox index --session <path>  # incremental upsert
blackbox query --tool demo.echo
blackbox query --kind claim.assert --limit 20
```

JSONL + seal remain the integrity source. Index is a cache only — not PASS.
