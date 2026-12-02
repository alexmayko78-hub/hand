"""Is the app a launch request names already running? (v29)

The second Muse (cold start, 2026-12-02) called launch for Chrome and the terminal while both
were open: each got a second window (Chrome's profile picker). A person clicking a Dock icon of a
running app gets the open window instead. So launch first looks for a window of that app and, if
there is one, brings it to the front rather than starting another copy.

A .desktop id (org.gnome.Calculator) and the name AT-SPI reports (gnome-calculator) differ, so the
names are taken from the .desktop file: the program in Exec, StartupWMClass, Name, and the last
part of the id. Self-contained (stdlib only) so the GUI helper can load it as is.
"""
from __future__ import annotations

import os
import shlex

NOT_APPS = ("gnome-shell", "gjs", "mutter-x11-frames")


def desktop_names(text, desk_id):
    """Lower-case names an app's windows may carry, from the .desktop file text and its id."""
    names, in_entry = set(), False
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("["):
            in_entry = line == "[Desktop Entry]"       # later sections are actions ("New Window")
            continue
        if not in_entry or "=" not in line:
            continue
        key, val = line.split("=", 1)
        if key == "Exec":
            try:
                parts = shlex.split(val)
            except ValueError:
                parts = val.split()
            for p in parts:
                if p == "env" or ("=" in p and not p.startswith("/")):
                    continue                               # env VAR=1 prog ...
                names.add(os.path.basename(p).lower())
                break
        elif key in ("StartupWMClass", "Name"):
            names.add(val.strip().lower())
    base = desk_id[:-8] if desk_id.endswith(".desktop") else desk_id
    names.add(base.lower())
    names.add(base.rsplit(".", 1)[-1].lower())
    for n in list(names):                              # google-chrome-stable -> google-chrome
        for suffix in ("-stable", "-beta", "-bin"):
            if n.endswith(suffix):
                names.add(n[: -len(suffix)])
    return {n for n in names if n}


def _same(a, b):
    """Exact match after spaces become dashes. No substrings: "code" (VS Code) is in "codex"."""
    return a.replace(" ", "-").replace("_", "-") == b.replace(" ", "-").replace("_", "-")


def running_windows(windows, names):
    """Windows (as listed by the helper: {"app", "title", ...}) whose app matches one of names."""
    out = []
    for w in windows:
        app = (w.get("app") or "").lower()
        if not app or app in NOT_APPS:
            continue
        if any(_same(app, n) for n in names):
            out.append(w)
    return out


def desktop_title(text):
    """The Name= of the [Desktop Entry] section (what the Activities search knows), or None."""
    in_entry = False
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("["):
            in_entry = line == "[Desktop Entry]"
        elif in_entry and line.startswith("Name="):
            return line[5:].strip() or None
    return None
