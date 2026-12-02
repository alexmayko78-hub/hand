"""Gate 8: regression set written by Kiro (owner choice 2026-11-25) for the v24 fixes: soft
keypad keys, gaps between key rows, the "☰" button and a top-bar menu left open. Not an unseen
set: Kiro knew the fixes when writing it, and results must say so
(docs/runs/31-Muse回归题-Kiro出题.md).

  PYTHONPATH=src python3 -m aimlayer.harness.gate8 setup|watch|check|clicks|restore --run-id R
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from . import gate6
from .gate4 import MARK, TEST
from .hybrid_rig import PRIVATE_ROOT

IDS = ["R1", "R2", "R3", "R4", "R5", "R6"]
WATCH_APPS = ("calculator", "tecla")
ANSWERS = {"R1": "47×38−296 = 1490", "R2": "6!÷4!−3² = 21", "R3": ("semicolon", "colon"),
           "R4": ("comma", "less"), "R5": "50.0", "R6": "Calculator window maximized"}
CALC_KEYS = {"button-mode": "'basic'", "window-maximized": "false"}


def setup(run_id):
    """Calculator back to Basic and not maximized. Kiro then starts `tecla us` and opens the clock
    menu by hand just before the prompt is sent (R1 starts with that menu open)."""
    if not (TEST / MARK).is_file():
        raise SystemExit("~/aimlayer-test is not the test folder")
    if subprocess.run(["pgrep", "-x", "gnome-calculato"], capture_output=True).returncode == 0:
        raise SystemExit("a Calculator is already running; close it first (it may be the owner's)")
    base = {"time": time.time(), "mouse_only": (Path.home() / ".config/muse-gui/mouse_only").is_file()}
    for k, v in CALC_KEYS.items():
        base[k] = subprocess.run(["gsettings", "get", "org.gnome.calculator", k],
                                 capture_output=True, text=True).stdout.strip()
        subprocess.run(["gsettings", "set", "org.gnome.calculator", k, v])
    pdir = PRIVATE_ROOT / run_id
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "base.json").write_text(json.dumps(base, indent=1))
    print("Calculator set to basic, not maximized; was", base)


def watch(run_id, timeout_s):
    gate6.IDS, gate6.WATCH_APPS = IDS, WATCH_APPS
    gate6.watch(run_id, timeout_s)


def check(run_id):
    pdir = PRIVATE_ROOT / run_id
    out = {"answers": ANSWERS,
           "judge": "all tasks by the claim screenshots, the AT-SPI text saved with each claim and "
                    "Muse's report; R6 by the claim screenshot (window-maximized is written only when "
                    "Calculator closes)",
           "window_maximized_now": subprocess.run(["gsettings", "get", "org.gnome.calculator",
                                                   "window-maximized"], capture_output=True,
                                                  text=True).stdout.strip(),
           "claims": {tid: gate6._ev(pdir, tid).get("claim") for tid in IDS}}
    (pdir / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def restore(run_id):
    """Back to the state saved by setup (Codex review 2026-11-27: it wrote the test defaults)."""
    base = json.loads((PRIVATE_ROOT / run_id / "base.json").read_text())
    flag = Path.home() / ".config/muse-gui/mouse_only"
    if base.get("mouse_only"):
        flag.touch()
    else:
        flag.unlink(missing_ok=True)
    for name in ("tecla", "gnome-calculato"):
        subprocess.run(["pkill", "-x", name])
    time.sleep(1)
    failed = [k for k in CALC_KEYS if k in base and subprocess.run(
        ["gsettings", "set", "org.gnome.calculator", k, base[k]]).returncode]
    print("restored to the saved state %s; failed: %s" % ({k: base.get(k) for k in CALC_KEYS}, failed or "none"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.gate8")
    ap.add_argument("cmd", choices=["setup", "watch", "check", "clicks", "restore"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--timeout-min", type=float, default=24 * 60)
    a = ap.parse_args(argv)
    if a.cmd == "watch":
        watch(a.run_id, a.timeout_min * 60)
        return 0
    fn = {"setup": setup, "check": check, "clicks": gate6.clicks, "restore": restore}[a.cmd]
    r = fn(a.run_id)
    if r is not None:
        print(json.dumps(r, ensure_ascii=False, indent=1, default=list))
    return 0


if __name__ == "__main__":
    sys.exit(main())
