#!/usr/bin/env bash
# Prepare an isolated working copy for a Grok task run through loop. Usage: prepare.sh F1
set -euo pipefail
name="$1"
src="$(cd "$(dirname "$0")/.." && pwd)"
dst="/tmp/aimlayer-${name}-work"
rm -rf "$dst"
mkdir -p "$dst/.kiro/specs"
cp -r "$src/src" "$src/tests" "$src/tasks-grok" "$dst/"
cp -r "$src/.kiro/specs" "$dst/.kiro/"; cp -r "$src/.kiro/steering" "$dst/.kiro/"; cp -r "$src/testset" "$dst/"
find "$dst" -name __pycache__ -type d -prune -exec rm -rf {} +
echo "prepared $dst"
