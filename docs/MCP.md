# MCP (DUP BlackBox)

stdio entrypoint: **`dup-blackbox-mcp`**.

```bash
pip install dup-blackbox
dup-blackbox-mcp --profile core --policy default
# full catalog:
dup-blackbox-mcp --profile full
# or:
uvx --from dup-blackbox dup-blackbox-mcp --profile core
```

Cursor sample: [`../examples/cursor-mcp.json`](../examples/cursor-mcp.json).

## Profiles

| Profile | tools/list | tools/call for hidden |
|---------|------------|------------------------|
| **`core`** (default) | **7** happy-path tools | `isError` + message to restart with `--profile full` |
| **`full`** | Full stub catalog (~49) | All handlers |

Core tools:

| Tool | Role |
|------|------|
| `blackbox_init` | Create sibling session dir |
| `blackbox_tool` | Record mcp.tools call/result |
| `blackbox_close` | Append session.close |
| `blackbox_seal` | Seal digests (optional pack) |
| `blackbox_holes` | Residual hole map |
| `blackbox_verify` | Digest verify (`ok=true` = digests matched) |
| `blackbox_pack` | Zip sealed session → `.bbpack.zip` |

Handlers for the full catalog stay in the process; only `tools/list` and the profile gate change.

Self-check: `dup-blackbox-mcp --selftest` (lists core, calls `blackbox_holes`, gates a full-only tool).

Live inventory of every stub name: `blackbox tools` (or `--html`) — catalog size, not a grade.

## Soft policy

- `--policy default|strict|off` — soft rate-limit / refuse (never hard ban as default).
- `--deny-tool PATTERN` — soft deny by name glob.
- `--policy-file PATH` — YAML/JSON soft policy (see `examples/policy.strict.yaml`).
- `--upstream -- <cmd…>` — record an upstream MCP without merging catalogs.

## Honesty

Recording / inventory ≠ mission readiness. Claim tools ban PASS/soak vocabulary where applicable.
`ok=true` on verify means digests matched at verify time.

Sibling products stay **separate MCPs** — no catalog merge.
