# Changelog

## [Unreleased]

- Optional ProofPack sibling bridge (`blackbox proofpack`) — soft refuse if CLI missing; requires prior `blackbox seal`.
- MCP stub shim tests; START_HERE / README bridge notes.

## [0.1.0] - 2026-12-12

Target release: v0.1.0

- Initial public v0: hash-chained session journal, hole map, seal/verify, CLI, loopback console, MCP recorder shim.
- Honesty: seal/verify ≠ PASS / ≠ soak / ≠ authentic; `ready` always false.
