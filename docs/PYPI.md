# PyPI (distribution only)

```bash
pip install dup-blackbox
uvx --from dup-blackbox dup-blackbox-mcp
```

Installing a wheel does **not** mean:

- session seal / hole map is green for any run
- Release Honesty attestation was verified
- PASS / soak / readiness (refused — pip ≠ honesty)

After download, prefer checking the wheel with Release Honesty
([`RELEASE_HONESTY.md`](RELEASE_HONESTY.md)):

```bash
gh attestation verify <wheel> \
  --repo Gruver87/dup-blackbox \
  --signer-workflow Gruver87/dup-blackbox/.github/workflows/publish.yml \
  --predicate-type https://github.com/Gruver87/dup-blackbox/predicate/release-honesty/v1
```

Trusted Publisher (OIDC) is configured for tag pushes `v*` via `.github/workflows/publish.yml`
(filename must match the PyPI publisher entry).
