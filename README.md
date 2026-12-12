# DUP BlackBox

<p align="center">
  <img src="docs/media/card-dup-blackbox.png" alt="dup-blackbox — Local MCP Flight Recorder" width="880" />
</p>

<p align="center">
  <strong>Local flight recorder for multi-MCP agent runs</strong><br/>
  Hash-chained events · seal · hole map · replay timeline
</p>

[![CI](https://github.com/Gruver87/dup-blackbox/actions/workflows/ci.yml/badge.svg)](https://github.com/Gruver87/dup-blackbox/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![DUP BlackBox MCP server – card on Glama](https://glama.ai/mcp/servers/Gruver87/dup-blackbox/badges/card.svg)](https://glama.ai/mcp/servers/Gruver87/dup-blackbox)
[![DUP BlackBox MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/Gruver87/dup-blackbox/badges/score.svg)](https://glama.ai/mcp/servers/Gruver87/dup-blackbox)

**Org:** [DUP Labs](https://github.com/Gruver87) · **Author:** Uladzimir Dabranski · **v0.2.72**

> Not PASS. Not soak. Not authentic. Not C2PA.  
> A green chain / seal means **these bytes were observed** — never that a mission is ready.

## Why

Agents call many MCP tools. When something fails (or “succeeds”), you get chat residue — not a sealed timeline. **BlackBox** records tool calls as an append-only hash chain, builds a **hole map** of what the journal still cannot prove, and seals digests locally.

Sibling products stay separate:

| Product | Role |
|---------|------|
| [`dup-presenter`](https://github.com/Gruver87/dup-presenter) | Local video engine ([BlackBox cinema EN](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-blackbox-cinema); RU deck in-repo) |
| [`dup-proofpack`](https://github.com/Gruver87/dup-proofpack) | Content-seal + RAS (optional later bridge) |
| [`dup-agent-roomba`](https://github.com/Gruver87/dup-agent-roomba) | AI junk cleaner |
| **dup-blackbox** | Agent/MCP flight recorder |

No MCP merge. No external audit required to run. No cloud keys for the happy path.

## Install

```bash
git clone https://github.com/Gruver87/dup-blackbox.git
cd dup-blackbox
pip install -e ".[dev]"
```

## Quick start

```bash
blackbox doctor
blackbox doctor --deep
blackbox doctor --deep --html
blackbox tools
blackbox tools --html
blackbox init --label demo
# use printed session path:
blackbox tool --session <path> --phase call --name demo --call-id c1
blackbox tool --session <path> --phase result --name demo --call-id c1 --result "{\"ok\":true}"
blackbox close --session <path>
blackbox close --session <path> --seal          # close + seal (+ optional --reindex/--pack)
blackbox holes --session <path>
blackbox holes --session <path> --html
blackbox seal --session <path>                  # also writes manifest.json
blackbox seal --session <path> --pack           # seal + .bbpack.zip
blackbox verify --session <path>
blackbox verify --session <path> --html
blackbox claim --session <path> --text "recorded demo.echo pair"
blackbox note --session <path> --text "lab checkpoint" --tag ops
blackbox readiness --session <path>   # always ready=false
blackbox readiness --session <path> --html
blackbox sessions --deep
blackbox sessions --status sealed --limit 20
blackbox sessions --html --deep
blackbox timeline --session <path> --kind 'operator.*' --limit 20
blackbox timeline --session <path> --html
blackbox cassette-export --session <path>
blackbox cassette-export --session <path> --html
blackbox diff --left <pathA> --right <pathB>
blackbox diff --left <pathA> --right <pathB> --html
blackbox lint README.md docs
blackbox lint README.md docs --html
blackbox gap --session <path> --reason "upstream restart"
blackbox seal --session <path> --reindex
blackbox report --session <path>
blackbox report --session <path> --html
blackbox manifest --session <path>
blackbox manifest --session <path> --html
blackbox pack --session <path>
blackbox pack-verify --pack <path>.bbpack.zip
blackbox pack-verify --pack <path>.bbpack.zip --html
blackbox prune --older-than-days 30          # dry-run
blackbox prune --older-than-days 30 --html
blackbox index
blackbox index --session <path>   # incremental upsert
blackbox query --tool demo.echo
blackbox query --tool demo.echo --html
blackbox ui   # http://127.0.0.1:8765/
```

Beginner path: [`docs/START_HERE.md`](docs/START_HERE.md).

## MCP shim

```bash
dup-blackbox-mcp
# soft rate-limit profiles (still soft refuse, never hard ban):
dup-blackbox-mcp --policy default   # 120/min
dup-blackbox-mcp --policy strict    # 30/min
dup-blackbox-mcp --policy off
dup-blackbox-mcp --deny-tool 'dangerous.*' --deny-tool 'legacy.wipe'
dup-blackbox-mcp --policy-file examples/policy.strict.yaml
# or record an upstream MCP without merging catalogs:
dup-blackbox-mcp --upstream -- python /path/to/other_mcp.py
```

```bash
blackbox policy --file examples/policy.strict.yaml
blackbox policy --profile strict --html
blackbox watch --session <path> --once
blackbox watch --session <path> --once --kind 'operator.*' --since-seq 2
blackbox watch --session <path> --once --html
```

Stub tools: `blackbox_doctor`, `blackbox_holes`, `blackbox_readiness`, `blackbox_claim`,
`blackbox_seal`, `blackbox_init`, `blackbox_close`, `blackbox_verify`, `blackbox_gap`,
`blackbox_index`, `blackbox_query`, `blackbox_report`, `blackbox_cassette`,
`blackbox_cassette_import`, `blackbox_diff`,
`blackbox_pack`, `blackbox_policy`, `blackbox_manifest`, `blackbox_pack_verify`,
`blackbox_unpack`, `blackbox_note`, `blackbox_sessions`, `blackbox_timeline`,
`blackbox_lint`, `blackbox_tools`, `blackbox_prune`, `blackbox_watch`,
`blackbox_proofpack`, `blackbox_redact`, `blackbox_event`, `blackbox_tool`,
`blackbox_pack_list`, `blackbox_health`
(claim bans PASS/soak vocabulary; readiness always false; gap contradicts continuity).

Cursor MCP sample: [`examples/cursor-mcp.json`](examples/cursor-mcp.json).  
Roadmap (honest, never PASS): [`docs/ROADMAP.md`](docs/ROADMAP.md).

v0.2.x treats the MCP stub tool names from `blackbox tools` as the stable local surface.

## Optional ProofPack sibling

After `blackbox seal` (not instead of it):

```bash
blackbox proofpack --session <path>
# or: blackbox proofpack --session <path> --dry-run
```

Requires `proofpack` on PATH (`pip install dup-proofpack`). Soft refuse if missing. Sibling artifact only — does not override BlackBox verify / never PASS.

## Honesty contract

| Signal | Means |
|--------|--------|
| `verify ok=true` | Digests matched |
| `.pill.checked` / satisfied rail | Observed integrity |
| `ready` | **Always false** in machine output |
| Hole map | Residual attack surface — not a grade |

## License

MIT
