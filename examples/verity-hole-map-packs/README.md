# Verity demo packs — hole_map present vs ABSENT

Built for AI Lounge / fail-closed check. **Not PASS.**

| Pack | Expected `pack-verify` |
|------|------------------------|
| `dup-blackbox-demo-intact.bbpack.zip` | `ok=true`, `ready=false`, hole_map **present** |
| `dup-blackbox-demo-stripped-no-hole-map.bbpack.zip` | `ok=false`, hole_map **ABSENT**, headline includes `sealed!=complete` |

```bash
blackbox pack-verify --pack dup-blackbox-demo-intact.bbpack.zip --json
blackbox pack-verify --pack dup-blackbox-demo-stripped-no-hole-map.bbpack.zip --json
```

```json
{
  "dup_blackbox": "0.2.79+",
  "note": "Demo only — not PASS / not audit. absent hole_map != empty map.",
  "intact": {
    "file": "dup-blackbox-demo-intact.bbpack.zip",
    "ok": true,
    "ready": false,
    "hole_map_present": true,
    "headline": "digests=match; hole_map=EMPTY (residual=0); sealed!=complete"
  },
  "stripped": {
    "file": "dup-blackbox-demo-stripped-no-hole-map.bbpack.zip",
    "ok": false,
    "ready": false,
    "hole_map_present": false,
    "missing": [
      "hole_map.json"
    ],
    "headline": "digests=match; hole_map=ABSENT; sealed!=complete"
  },
  "commands": [
    "blackbox pack-verify --pack dup-blackbox-demo-intact.bbpack.zip --json",
    "blackbox pack-verify --pack dup-blackbox-demo-stripped-no-hole-map.bbpack.zip --json"
  ]
}
```

