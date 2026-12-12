# CLI map (DUP BlackBox)

Full command reference. First steps: [`../README.md`](../README.md) → **Try it (3 commands)**.

Honesty: inventory / digests / hole map ≠ PASS / ≠ soak / ≠ authentic. `ready` is always false.

## Doctor / inventory

```bash
blackbox doctor
blackbox doctor --deep
blackbox doctor --deep --html
blackbox health
blackbox tools
blackbox tools --html
blackbox lint README.md docs
blackbox lint README.md docs --html
```

## Session lifecycle

```bash
blackbox init --label demo
blackbox tool --session <path> --phase call --name demo --call-id c1
blackbox tool --session <path> --phase result --name demo --call-id c1 --result "{\"ok\":true}"
blackbox close --session <path>
blackbox close --session <path> --seal          # close + seal (+ optional --reindex/--pack)
blackbox seal --session <path>                  # also writes manifest.json
blackbox seal --session <path> --pack           # seal + .bbpack.zip (+ verify_offline.html)
blackbox seal --session <path> --reindex
blackbox verify --session <path>
blackbox verify --session <path> --html
blackbox holes --session <path>
blackbox holes --session <path> --html
blackbox readiness --session <path>             # always ready=false
blackbox readiness --session <path> --html
```

## Claims / notes / gaps

```bash
blackbox claim --session <path> --text "recorded demo.echo pair"
blackbox note --session <path> --text "lab checkpoint" --tag ops
blackbox gap --session <path> --reason "upstream restart"
```

## Pack / recipient HTML

```bash
blackbox pack --session <path>
blackbox pack-html --pack <path>.bbpack.zip     # browser SHA-256 only — never PASS
blackbox pack-verify --pack <path>.bbpack.zip
blackbox pack-verify --pack <path>.bbpack.zip --html
blackbox pack-list --pack <path>.bbpack.zip
blackbox unpack --pack <path>.bbpack.zip
```

## Timeline / report / sessions

```bash
blackbox timeline --session <path> --kind 'operator.*' --limit 20
blackbox timeline --session <path> --html
blackbox report --session <path>
blackbox report --session <path> --html
blackbox manifest --session <path>
blackbox sessions --deep
blackbox sessions --status sealed --limit 20
blackbox sessions --html --deep
blackbox cassette-export --session <path>
blackbox cassette-export --session <path> --html
blackbox diff --left <pathA> --right <pathB>
blackbox diff --left <pathA> --right <pathB> --html
```

## Index / query / prune

```bash
blackbox index
blackbox index --session <path>
blackbox query --tool demo.echo
blackbox query --tool demo.echo --html
blackbox prune --older-than-days 30             # dry-run
blackbox prune --older-than-days 30 --html
blackbox session-delete --session <path> --confirm
```

## MCP / policy / watch / UI

```bash
dup-blackbox-mcp
dup-blackbox-mcp --policy default               # 120/min soft limit
dup-blackbox-mcp --policy strict                # 30/min
dup-blackbox-mcp --policy off
dup-blackbox-mcp --deny-tool 'dangerous.*'
dup-blackbox-mcp --policy-file examples/policy.strict.yaml
dup-blackbox-mcp --upstream -- python /path/to/other_mcp.py

blackbox policy --file examples/policy.strict.yaml
blackbox policy --profile strict --html
blackbox watch --session <path> --once
blackbox watch --session <path> --once --html
blackbox ui                                     # http://127.0.0.1:8765/
```

## Optional ProofPack sibling (soft dep)

```bash
blackbox proofpack --session <path>
blackbox proofpack --session <path> --dry-run
```

Requires `proofpack` on PATH. Soft refuse if missing. Does not override BlackBox verify / never PASS.

## Release Honesty (maintainers)

```bash
python -m build
blackbox release-honesty dist -o release_honesty
```

Tag `v*` triggers OIDC attest + PyPI via `publish.yml` — [`RELEASE_HONESTY.md`](RELEASE_HONESTY.md).
