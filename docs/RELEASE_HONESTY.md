# Release Honesty (not SLSA theatre)

Tag push `v*` builds wheel + sdist, attests digests with GitHub OIDC / Sigstore
keyless, publishes to PyPI, and attaches artifacts to the GitHub Release.

Predicate type:

`https://github.com/Gruver87/dup-blackbox/predicate/release-honesty/v1`

## What it proves

- Artifact digests were bound in a GitHub Actions run for this repository
- Certificate identity is the pinned release workflow (OIDC)

## What it does **not** prove

- SLSA Build level
- Authorship / authentic / PASS / soak (honesty refuse)
- Any session seal, hash-chain, or hole map
- Mission readiness (`ready` stays false by contract)
- PyPI mirror integrity after download (re-verify digests)

## Verify

```bash
gh attestation verify dist/dup_blackbox-*.whl \
  --repo Gruver87/dup-blackbox \
  --signer-workflow Gruver87/dup-blackbox/.github/workflows/release.yml \
  --predicate-type https://github.com/Gruver87/dup-blackbox/predicate/release-honesty/v1
```

Or locally after `python -m build`:

```bash
blackbox release-honesty dist -o release_honesty
```
