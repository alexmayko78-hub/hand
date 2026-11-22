#!/bin/sh
# Turn on the accessibility tree for Electron apps that hide it by default, by adding
# --force-renderer-accessibility to their launcher in ~/.local/share/applications.
# The app must be restarted to pick it up. Reversible:
#   sh scripts/enable_a11y_apps.sh --restore
# Checked 2026-11-21: LX Music shows 3 AT-SPI nodes without the flag and 133 with it.
# Grok Bot's launcher already had the flag. Telegram (Qt) needs nothing.
# 2026-11-22: WorkBuddy and Upscayl (Electron, only system launchers) get a user copy with the flag.
set -eu
APPS="lx-music-desktop.desktop workbuddy.desktop upscayl.desktop"
DIR="$HOME/.local/share/applications"
for f in $APPS; do
  p="$DIR/$f"
  b="$p.aimlayer-backup"
  if [ "${1:-}" = "--restore" ]; then
    if [ -f "$b" ] && [ "$(cat "$b")" = "AIMLAYER-NEW" ]; then rm -f "$p" "$b"; echo "removed $p (the system launcher applies again)"
    elif [ -f "$b" ]; then mv "$b" "$p"; echo "restored $p"; else echo "no backup for $p"; fi
    continue
  fi
  if [ ! -f "$p" ] && [ -f "/usr/share/applications/$f" ]; then
    # only a system launcher: put a user copy in front of it; --restore deletes the copy again
    cp -p "/usr/share/applications/$f" "$p"
    echo "AIMLAYER-NEW" > "$b"
    sed -i '0,/^Exec=/{s|^\(Exec=[^ ]*\)|\1 --force-renderer-accessibility|}' "$p"
    echo "enabled (user copy): $f"; grep '^Exec=' "$p" | head -1
    continue
  fi
  if [ ! -f "$p" ]; then echo "skip $f: no launcher"; continue; fi
  if grep -q -- "--force-renderer-accessibility" "$p"; then echo "already on: $f"; continue; fi
  cp -p "$p" "$b"
  # Add the flag right after the program path on the main Exec= line (not on Actions).
  sed -i '0,/^Exec=/{s|^\(Exec=[^ ]*\)|\1 --force-renderer-accessibility|}' "$p"
  echo "enabled: $f"; grep '^Exec=' "$p" | head -1
done
update-desktop-database "$DIR" 2>/dev/null || true
