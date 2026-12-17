# Verity demo packs — hole_map present vs ABSENT

Built for AI Lounge / fail-closed check. **Not PASS / not audit.**

| Pack | Expected `pack-verify` |
|------|------------------------|
| `dup-blackbox-demo-intact.bbpack.zip` | `ok=true`, `ready=false`, hole_map **present** (EMPTY) |
| `dup-blackbox-demo-stripped-no-hole-map.bbpack.zip` | `ok=false`, hole_map **ABSENT**, headline includes `sealed!=complete` |

Stripped `ok=false` + `missing: ["hole_map.json"]` is the **correct** result for that zip — not a broken download. Digests of remaining members can still match while coverage fails closed on an absent map. Intact EMPTY still stays `ready=false`.

## Commands

```bash
blackbox pack-verify --pack dup-blackbox-demo-intact.bbpack.zip --json
blackbox pack-verify --pack dup-blackbox-demo-stripped-no-hole-map.bbpack.zip --json
```

## Expected JSON (full CLI fixtures)

Captured `pack-verify --json` output for a first-time reader / local diff:

| Command | Fixture file |
|---------|--------------|
| intact pack | [`intact.pack-verify.json`](./intact.pack-verify.json) |
| stripped pack | [`stripped.pack-verify.json`](./stripped.pack-verify.json) |

Key fields to look for:

| | intact | stripped |
|--|--------|----------|
| `ok` | `true` | `false` |
| `ready` | `false` | `false` |
| `missing` | `[]` | `["hole_map.json"]` |
| `handoff.headline` | `digests=match; hole_map=EMPTY (residual=0); sealed!=complete` | `digests=match; hole_map=ABSENT; sealed!=complete` |

## Compact summary (same expectations)

```json
{
  "dup_blackbox": "0.2.79+",
  "note": "Demo only — not PASS / not audit. absent hole_map != empty map.",
  "intact": {
    "file": "dup-blackbox-demo-intact.bbpack.zip",
    "ok": true,
    "ready": false,
    "hole_map_present": true,
    "fixture": "intact.pack-verify.json",
    "headline": "digests=match; hole_map=EMPTY (residual=0); sealed!=complete"
  },
  "stripped": {
    "file": "dup-blackbox-demo-stripped-no-hole-map.bbpack.zip",
    "ok": false,
    "ready": false,
    "hole_map_present": false,
    "missing": ["hole_map.json"],
    "fixture": "stripped.pack-verify.json",
    "headline": "digests=match; hole_map=ABSENT; sealed!=complete"
  },
  "commands": [
    "blackbox pack-verify --pack dup-blackbox-demo-intact.bbpack.zip --json",
    "blackbox pack-verify --pack dup-blackbox-demo-stripped-no-hole-map.bbpack.zip --json"
  ]
}
```
