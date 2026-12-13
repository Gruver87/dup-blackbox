# DUP BlackBox

<p align="center">
  <a href="https://github.com/Gruver87/dup-blackbox">
    <img src="https://raw.githubusercontent.com/Gruver87/Gruver87/main/assets/card-dup-blackbox.png" alt="dup-blackbox — Local MCP Flight Recorder" width="880" />
  </a>
</p>

[![CI](https://github.com/Gruver87/dup-blackbox/actions/workflows/ci.yml/badge.svg)](https://github.com/Gruver87/dup-blackbox/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![Release](https://img.shields.io/github/v/release/Gruver87/dup-blackbox?include_prereleases)](https://github.com/Gruver87/dup-blackbox/releases)
[![PyPI](https://img.shields.io/pypi/v/dup-blackbox.svg)](https://pypi.org/project/dup-blackbox/)
[![DUP BlackBox MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/Gruver87/dup-blackbox/badges/score.svg)](https://glama.ai/mcp/servers/Gruver87/dup-blackbox)
[![DUP BlackBox MCP server – card on Glama](https://glama.ai/mcp/servers/Gruver87/dup-blackbox/badges/card.svg)](https://glama.ai/mcp/servers/Gruver87/dup-blackbox)
[![DUP BlackBox MCP on mcprush](https://mcprush.com/badge/dup-blackbox-mcp/score.svg)](https://mcprush.com/to/dup-blackbox-mcp?ref=badge)
[![DUP BlackBox — listed on Serverdex](https://serverdex.io/brand/badge.svg)](https://serverdex.io/server/io-github-gruver87-dup-blackbox?utm_source=badge)

**DUP BlackBox** is a local flight recorder for multi-MCP agent runs: hash-chained
events, seal, hole map, and replay timeline. A green chain means **these bytes were
observed** — never that a mission is ready.

> Not PASS. Not soak. Not authentic. Not C2PA.  
> `ready` is always **false** in machine output.

Repo: https://github.com/Gruver87/dup-blackbox · **v0.2.77**

Cinema (Presenter sibling): [**`media-dup-blackbox-cinema`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-blackbox-cinema) · trailer ≠ PASS.

Sibling content seal: [`dup-proofpack`](https://github.com/Gruver87/dup-proofpack) (`blackbox proofpack` after local seal — soft dep, **no MCP merge**).

---

## Try it (3 commands)

```bash
pip install dup-blackbox
blackbox init --label demo
# record tools / close, then:
blackbox seal --session <path> --pack && blackbox holes --session <path>
```

Or MCP without a permanent install:

```bash
uvx --from dup-blackbox dup-blackbox-mcp
```

`holes` prints residual rails (what the journal still cannot prove).  
`blackbox pack-html --pack <path>.bbpack.zip` writes a browser SHA-256 page for
recipients — **hash only**, not full seal/chain verify, never PASS.

Beginner path: [`docs/START_HERE.md`](docs/START_HERE.md). Full CLI: [`docs/CLI_MAP.md`](docs/CLI_MAP.md).

---

## Install

```bash
pip install dup-blackbox
# editable / contributors:
pip install -e ".[dev]"
```

Cursor MCP (stdio): [`examples/cursor-mcp.json`](examples/cursor-mcp.json) — supports
`dup-blackbox-mcp` on PATH or `uvx --from dup-blackbox dup-blackbox-mcp`.

Docker (stdio MCP):

```bash
docker build -t dup-blackbox-mcp .
docker run --rm -i -v "%CD%:/work" -w /work dup-blackbox-mcp
```

Wheel install is distribution only — see [`docs/PYPI.md`](docs/PYPI.md) /
[`docs/RELEASE_HONESTY.md`](docs/RELEASE_HONESTY.md).

---

## What you get

| Surface | Command / artifact | Honesty |
|---------|-------------------|---------|
| Session | `blackbox init` / `tool` / `close` | append-only hash chain |
| Seal | `blackbox seal` | digests of observed bytes |
| Hole map | `blackbox holes` | residual rails — not a grade |
| Verify | `blackbox verify` | `ok=true` = digests matched |
| Pack | `blackbox pack` → `.bbpack.zip` | frozen inspection zip + `verify_offline.html` |
| Recipient HTML | `blackbox pack-html` | browser SHA-256 only — never PASS |
| Readiness | `blackbox readiness` | **always** `ready=false` |
| MCP | `dup-blackbox-mcp` | soft refuse / rate-limit — no hard bans |
| ProofPack sibling | `blackbox proofpack` | soft dep after seal — two products, no merge |
| Release tool | `release-honesty` + tag `v*` | OIDC digest bind for wheel/sdist only |
| Console | `blackbox ui` | loopback http://127.0.0.1:8765/ |

Honesty Console (localhost). Checked = observed integrity, **not PASS**. `ready` is always false.

| Русский | English |
|---------|---------|
| ![пульт RU](docs/console/console-ru.png) | ![console EN](docs/console/console-en.png) |

Stable MCP surface: **49** tools — `blackbox tools` (or `--html`) for the live list.

---

## Honesty contract

| Signal | Means |
|--------|--------|
| `verify ok=true` | Digests matched |
| `.pill.checked` / satisfied rail | Observed integrity |
| `ready` | **Always false** in machine output |
| Hole map | Residual attack surface — not a grade |
| Browser HTML match | Listed bytes matched — not seal/chain verify |

---

## Sibling products (no MCP merge)

| Product | Role |
|---------|------|
| [`dup-presenter`](https://github.com/Gruver87/dup-presenter) | Local video engine |
| [`dup-proofpack`](https://github.com/Gruver87/dup-proofpack) | Content-seal + RAS |
| [`dup-agent-roomba`](https://github.com/Gruver87/dup-agent-roomba) | AI junk cleaner |
| **dup-blackbox** | Agent/MCP flight recorder |

---

## Docs

| Doc | Topic |
|-----|--------|
| [`docs/START_HERE.md`](docs/START_HERE.md) | First session |
| [`docs/CLI_MAP.md`](docs/CLI_MAP.md) | Full CLI reference |
| [`docs/MCP.md`](docs/MCP.md) | MCP tools (if present) |
| [`docs/RELEASE_HONESTY.md`](docs/RELEASE_HONESTY.md) | Tag `v*` OIDC attest — not SLSA |
| [`docs/PYPI.md`](docs/PYPI.md) | Wheel = distribution only |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Honest roadmap — never PASS |

---

## License & cite

MIT — [`LICENSE`](LICENSE). Cite: [`CITATION.cff`](CITATION.cff).  
Security: [`SECURITY.md`](SECURITY.md). Contributing: [`CONTRIBUTING.md`](CONTRIBUTING.md).

Author: **Uladzimir Dabranski (D.U.P.)** · Org: **DUP Labs**
