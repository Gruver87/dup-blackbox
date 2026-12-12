#!/usr/bin/env bash
set -euo pipefail
ROOT="${TMPDIR:-/tmp}/dup-blackbox-demo"
rm -rf "$ROOT"
SESSION=$(blackbox --json init --dir "$ROOT" --label demo | python -c "import sys,json; print(json.load(sys.stdin)['session'])")
blackbox tool --session "$SESSION" --phase call --name demo.echo --call-id c1 --arguments '{"msg":"hi"}'
blackbox tool --session "$SESSION" --phase result --name demo.echo --call-id c1 --result '{"ok":true}'
blackbox close --session "$SESSION"
blackbox holes --session "$SESSION" --json | head
blackbox seal --session "$SESSION" --json
blackbox verify --session "$SESSION" --json
echo "session=$SESSION"
