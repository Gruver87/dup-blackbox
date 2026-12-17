## Lounge reply (EN) — Verity Builds, hole_map packs

Yes — side-by-side demo packs (0.2.79 fail-closed behavior):

1. **Intact** — `dup-blackbox-demo-intact.bbpack.zip`  
   `pack-verify`: `ok=true`, `ready=false`, `hole_map` **present** (here EMPTY residual=0). Headline still carries `sealed!=complete`.

2. **Stripped** — `dup-blackbox-demo-stripped-no-hole-map.bbpack.zip`  
   Same session, but `hole_map.json` / `hole_map.html` removed from the zip **and** dropped from `pack_manifest.json`.  
   `pack-verify`: `ok=false`, `missing: ["hole_map.json"]`, headline  
   `digests=match; hole_map=ABSENT; sealed!=complete`.

So: digests can still match while coverage receipt is ABSENT — fail-closed, not “sealed means complete.”

```bash
pip install "dup-blackbox>=0.2.79"
blackbox --json pack-verify --pack dup-blackbox-demo-intact.bbpack.zip
blackbox --json pack-verify --pack dup-blackbox-demo-stripped-no-hole-map.bbpack.zip
```

Unit fixture (same edge): `tests/test_pack_prune.py` → `test_pack_verify_absent_hole_map_fails_closed`.

Artifacts path (local until published): `examples/verity-hole-map-packs/` in `dup-blackbox` (README + both zips + pack-verify HTML/JSON).

Not PASS / not audit — just a reproducible ABSENT vs present check.
