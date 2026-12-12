# Contributing

Thanks for looking at **DUP BlackBox** (DUP Labs).

## Rules that keep the brand honest

1. **Fail-closed** — refuse silent green. Absence of a gap event ≠ continuity satisfied.
2. **No dishonest vocabulary** in claims/docs (honesty refuse): never PASS,
   never authentic, never soak theatre, never `ready=true`, no invented readiness.
3. **Hole map ≠ grade** — residual rails stay residual.
4. **No MCP merge** with ProofPack / Presenter / Roomba catalogs.
5. Unit tests + `blackbox lint` are the local gate; do not invent soak / never PASS from pytest.

## Dev loop

```bash
pip install -e ".[dev]"
pytest -q
blackbox lint README.md CHANGELOG.md docs examples
```

## Docs map

Start at [`README.md`](README.md) → [`docs/CLI_MAP.md`](docs/CLI_MAP.md).

## License

MIT. By contributing you agree your changes are under the same license.
