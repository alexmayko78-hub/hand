"""Cold start: a second Muse account that has never used HAND reads only AGENTS.md and the guide,
then does three Calculator tasks in normal mode (do, keys, screenshot clicks all allowed; no
command line). Tasks by Kiro. Measures whether HAND explains itself, where the controller gets
stuck, and the time per step (docs/runs/32-冷启动-第二个Muse.md).

  PYTHONPATH=src python3 -m aimlayer.harness.cold setup|watch|check|times|restore --run-id R
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import gate6
from .hybrid_rig import PRIVATE_ROOT

IDS = ["C1", "C2", "C3"]
WATCH_APPS = ("calculator",)
ANSWERS = {"C1": "125×8−37 = 963", "C2": "2^10 = 1024 (x^y key, Advanced mode)", "C3": "50.0"}
CALC_KEYS = ("button-mode", "window-maximized")
AUDIT = Path.home() / ".local/state/muse-gui/audit.jsonl"


def _get(k):
    return subprocess.run(["gsettings", "get", "org.gnome.calculator", k],
                          capture_output=True, text=True).stdout.strip()


def setup(run_id):
    if subprocess.run(["pgrep", "-x", "gnome-calculato"], capture_output=True).returncode == 0:
        raise SystemExit("a Calculator is already running; close it first (it may be the owner's)")
    pdir = PRIVATE_ROOT / run_id
    pdir.mkdir(parents=True, exist_ok=True)
    base = {"time": time.time(), "mouse_only": (Path.home() / ".config/muse-gui/mouse_only").is_file()}
    base.update({k: _get(k) for k in CALC_KEYS})
    (pdir / "base.json").write_text(json.dumps(base, indent=1))
    (Path.home() / ".config/muse-gui/mouse_only").unlink(missing_ok=True)      # normal mode
    subprocess.run(["gsettings", "set", "org.gnome.calculator", "button-mode", "basic"])
    subprocess.run(["gsettings", "set", "org.gnome.calculator", "window-maximized", "false"])
    print("normal mode, Calculator basic; saved", base)


def watch(run_id, timeout_s):
    gate6.IDS, gate6.WATCH_APPS = IDS, WATCH_APPS
    gate6.watch(run_id, timeout_s)


def times(run_id):
    """Per-request timeline of the run from the audit log: action type, helper result, and the
    gap since the previous request (mostly the controller thinking)."""
    pdir = PRIVATE_ROOT / run_id
    t0 = json.loads((pdir / "base.json").read_text())["time"]
    rows = [json.loads(l) for l in AUDIT.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if datetime.fromisoformat(r["time"]).timestamp() >= t0
            and r.get("type") not in ("click_detail", "key_guard")]
    out, last = [], None
    for r in rows:
        t = datetime.fromisoformat(r["time"]).timestamp()
        out.append({"t": time.strftime("%H:%M:%S", time.localtime(t)), "gap_s": round(t - last, 1) if last else None,
                    "op": r.get("op"), "type": r.get("type"), "route": r.get("route"),
                    "reason": r.get("reason"), "task": r.get("task"), "status": r.get("status"),
                    "recorded": r.get("recorded")})
        last = t
    (pdir / "times.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return {"requests": len(out), "refused": sum(1 for r in out if r["route"] == "refused"),
            "file": str(pdir / "times.json")}


def check(run_id):
    pdir = PRIVATE_ROOT / run_id
    out = {"answers": ANSWERS, "claims": {t: gate6._ev(pdir, t).get("claim") for t in IDS},
           "evidence": {t: gate6._ev(pdir, t).get("evidence") for t in IDS},
           "judge": "claim screenshots and saved evidence images vs. the claimed text"}
    (pdir / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def restore(run_id):
    base = json.loads((PRIVATE_ROOT / run_id / "base.json").read_text())
    subprocess.run(["pkill", "-x", "gnome-calculato"])
    time.sleep(1)
    for k in CALC_KEYS:
        if k in base:
            subprocess.run(["gsettings", "set", "org.gnome.calculator", k, base[k]])
    if base.get("mouse_only"):
        (Path.home() / ".config/muse-gui/mouse_only").touch()
    print("restored", {k: base.get(k) for k in CALC_KEYS + ("mouse_only",)})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.cold")
    ap.add_argument("cmd", choices=["setup", "watch", "check", "times", "restore"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--timeout-min", type=float, default=24 * 60)
    a = ap.parse_args(argv)
    if a.cmd == "watch":
        watch(a.run_id, a.timeout_min * 60)
        return 0
    r = {"setup": setup, "check": check, "times": times, "restore": restore}[a.cmd](a.run_id)
    if r is not None:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
