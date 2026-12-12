# Security

## What BlackBox claims

Integrity of **observed session bytes** under stated assumptions: hash-chained
events, local seal digests, pack member digests. Machine readiness is always
`ready=false`. Hole maps list residual attack surface — not a score.

## What BlackBox does **not** claim

- Authorship, authenticity, “human-made”, or truth of tool results
- PASS / soak / audit readiness from a green verify (honesty refuse)
- That missing `capture.gap` means continuity is satisfied
- ProofPack / Presenter / Roomba guarantees (siblings stay separate)

## Reporting

Open a GitHub issue on https://github.com/Gruver87/dup-blackbox/issues  
Do not file “this session is ready / PASS” — that vocabulary is refused by design.

## Supply chain (this repo’s releases)

Tag `v*` builds use **Release Honesty** OIDC attestations (not SLSA Build theatre).
Verify wheels with `gh attestation verify` — see [`docs/RELEASE_HONESTY.md`](docs/RELEASE_HONESTY.md).
