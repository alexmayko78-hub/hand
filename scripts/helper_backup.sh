#!/bin/sh
# Rollback copy of the live GUI helper before patching. Restore with:
#   cp <backup dir>/muse-gui-helper.py ~/.local/lib/muse-gui/ && rm -f ~/.local/lib/muse-gui/aimlayer_a11y.py
#   systemctl --user restart muse-gui-helper
set -eu
d="$HOME/.local/lib/muse-gui/backup-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$d"
cp -p "$HOME/.local/lib/muse-gui/muse-gui-helper.py" "$d/"
[ -f "$HOME/.local/lib/muse-gui/aimlayer_a11y.py" ] && cp -p "$HOME/.local/lib/muse-gui/aimlayer_a11y.py" "$d/"
sha256sum "$d"/*
echo "backup: $d"
