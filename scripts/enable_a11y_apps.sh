#!/bin/sh
# Turn on the accessibility tree for Electron apps that hide it by default, by adding
# --force-renderer-accessibility to their launcher in ~/.local/share/applications.
# The app must be restarted to pick it up. Reversible:
#   sh scripts/enable_a11y_apps.sh --restore
# Checked 2026-11-21: LX Music shows 3 AT-SPI nodes without the flag and 133 with it.
# Grok Bot's launcher already had the flag. Telegram (Qt) needs nothing.
set -eu
APPS="lx-music-desktop.desktop"
DIR="$HOME/.local/share/applications"
for f in $APPS; do
  p="$DIR/$f"
  b="$p.aimlayer-backup"
  if [ "${1:-}" = "--restore" ]; then
    if [ -f "$b" ]; then mv "$b" "$p"; echo "restored $p"; else echo "no backup for $p"; fi
    continue
  fi
  if [ ! -f "$p" ]; then echo "skip $f: no launcher in $DIR"; continue; fi
  if grep -q -- "--force-renderer-accessibility" "$p"; then echo "already on: $f"; continue; fi
  cp -p "$p" "$b"
  # Add the flag right after the program path on the main Exec= line (not on Actions).
  sed -i '0,/^Exec=/{s|^\(Exec=[^ ]*\)|\1 --force-renderer-accessibility|}' "$p"
  echo "enabled: $f"; grep '^Exec=' "$p" | head -1
done
update-desktop-database "$DIR" 2>/dev/null || true
