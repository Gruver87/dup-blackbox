# MCP (DUP BlackBox)

stdio server entrypoint: **`dup-blackbox-mcp`**.

```bash
pip install dup-blackbox
dup-blackbox-mcp --policy default
# or:
uvx --from dup-blackbox dup-blackbox-mcp
```

Cursor sample: [`../examples/cursor-mcp.json`](../examples/cursor-mcp.json).

Stable tool count: run `blackbox tools` (or `--html`) — currently **49** stub tools.
Do not treat an old short list as complete.

## Soft policy

- `--policy default|strict|off` — soft rate-limit / refuse (never hard ban as default).
- `--deny-tool PATTERN` — soft deny by name glob.
- `--policy-file PATH` — YAML/JSON soft policy (see `examples/policy.strict.yaml`).
- `--upstream -- <cmd…>` — record an upstream MCP without merging catalogs.

## Honesty

Recording / inventory ≠ PASS / ≠ soak. Claim tools ban PASS/soak vocabulary.
`blackbox_readiness` (and CLI) always report `ready=false`.

Sibling products ([`dup-proofpack`](https://github.com/Gruver87/dup-proofpack),
[`dup-presenter`](https://github.com/Gruver87/dup-presenter),
[`dup-agent-roomba`](https://github.com/Gruver87/dup-agent-roomba)) stay **separate MCPs** —
no catalog merge.
