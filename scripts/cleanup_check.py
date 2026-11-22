"""Live check of the cleanup (Gate 2 task 3) on decoy windows only.

Each scenario provokes one mistake kind by clicking a decoy's own teal button (or, for case a, the
teal area of a maximised decoy behind a freshly opened Calculator), then plans and runs the cleanup
with real keys (through the live helper) and checks the result against the decoy's own log and the
window list. Nothing of the owner's is clicked or typed into.

  PYTHONPATH=src python3 scripts/cleanup_check.py --out testset/runs/cleanup-check-<date> [scenarios]
"""
import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decoy_check as D                                     # noqa: E402
from hcall import one                                       # noqa: E402
from aimlayer.cleanup import (log_mistake, make_ops, plan_cleanup, run_cleanup,  # noqa: E402
                              snapshot_state)
from aimlayer.harness.decoy_app import DECOY_RGB            # noqa: E402
from aimlayer.local_desktop import LocalDesktop             # noqa: E402
from PIL import Image                                       # noqa: E402
import io                                                   # noqa: E402


def idle_ms():
    out = subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor",
                          "--object-path", "/org/gnome/Mutter/IdleMonitor/Core",
                          "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime"],
                         capture_output=True, text=True).stdout
    return int(out.split()[1].rstrip(",)"))


def wait_idle(min_s=15, max_wait=120):
    end = time.time() + max_wait
    while idle_ms() < min_s * 1000:
        if time.time() > end:
            raise SystemExit("owner is using the computer; stopped")
        time.sleep(3)


def key(keys):
    r = one({"type": "key", "keys": keys})
    if r.get("status") not in (None, 200):
        raise RuntimeError("key refused: %s" % r)


def focus(app):
    search = {"calculator": "Calculator"}.get(app)
    if not search:
        return False, "%s cannot be searched in Activities" % app
    r = one({"type": "focus_app", "app": app, "search": search})
    return r.get("verified") == "atspi_state", r.get("verified") or r.get("reason")


def teal_point(desk, candidates):
    """First candidate (physical px) whose 7x7 neighbourhood is all decoy teal on a full shot."""
    shot = desk.screenshot(scale=1.0)
    img = Image.open(io.BytesIO(shot.png)).convert("RGB")
    for x, y in candidates:
        if all(max(abs(a - b) for a, b in zip(img.getpixel((x + dx, y + dy)), DECOY_RGB)) <= 8
               for dx in range(-3, 4) for dy in range(-3, 4)):
            return x, y
    return None


def run_case(desk, name, target, before, click, decoy_log, out):
    click()
    time.sleep(1.5)
    after = snapshot_state(D.be)
    steps = plan_cleanup(before, after, target)
    ops = make_ops(lambda: snapshot_state(D.be), key, focus, before)
    res = run_cleanup(steps, ops, lambda: snapshot_state(D.be), before, target)
    ev = [e["event"] + ("(%s)" % e["key"] if "key" in e else "") for e in D.events(decoy_log)]
    row = {"scenario": name, "target": target, "plan": [s["op"] for s in steps], "cleanup": res["cleanup"],
           "steps": [(s["step"]["op"], s["ok"], s["detail"]) for s in res["steps"]],
           "incomplete": res["incomplete"], "left": res["left"], "decoy_events": ev,
           "front_end": snapshot_state(D.be)["front"]}
    log_mistake({"app": target, "scenario": name, "plan": row["plan"], "cleanup": res["cleanup"],
                 "steps": row["steps"], "left": res["left"]}, os.path.join(out, "mistakes.jsonl"))
    print(json.dumps(row, ensure_ascii=False))
    with open(os.path.join(out, "cases.jsonl"), "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def decoy_case(desk, kind, out):
    wait_idle()
    p, log = D.start(kind, "Decoy %s" % kind)
    try:
        if not D.wait_window("Decoy %s" % kind):
            print(json.dumps({"scenario": kind, "env_blocked": "decoy window not seen"}))
            return
        time.sleep(1.0)
        before = snapshot_state(D.be)
        if not before["front"] or before["front"][2] != "Decoy %s" % kind:
            print(json.dumps({"scenario": kind, "env_blocked": "decoy not in front: %s" % before["front"]}))
            return
        run_case(desk, kind, "decoy_app", before, lambda: D.click_teal(desk), log, out)
    finally:
        D.stop(p, log)
        time.sleep(1.0)


def raised_case(desk, out):
    wait_idle()
    if subprocess.run(["pgrep", "-x", "gnome-calculator"], capture_output=True).returncode == 0:
        print(json.dumps({"scenario": "cover", "env_blocked": "Calculator already running (owner's)"}))
        return
    p, log = D.start("cover", "Decoy cover")
    calc = None
    try:
        if not D.wait_window("Decoy cover"):
            print(json.dumps({"scenario": "cover", "env_blocked": "cover not seen"}))
            return
        time.sleep(1.0)
        calc = subprocess.Popen(["gnome-calculator"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.time() + 10
        while time.time() < end:
            f = snapshot_state(D.be)["front"]
            if f and "calculator" in f[0].lower():
                break
            time.sleep(0.3)
        time.sleep(1.0)
        before = snapshot_state(D.be)
        if not before["front"] or "calculator" not in before["front"][0].lower():
            print(json.dumps({"scenario": "cover", "env_blocked": "Calculator not in front: %s" % before["front"]}))
            return
        pt = teal_point(desk, [(150, 300), (150, 1200), (2400, 300), (2400, 1200), (1280, 1300)])
        if not pt:
            print(json.dumps({"scenario": "cover", "env_blocked": "no teal point outside Calculator"}))
            return
        run_case(desk, "cover_behind_target", "calculator", before, lambda: desk.click(*pt), log, out)
    finally:
        if calc:
            calc.terminate()
            try:
                calc.wait(5)
            except subprocess.TimeoutExpired:
                calc.kill()
        D.stop(p, log)
        time.sleep(1.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("cases", nargs="*", default=["opens_window", "menu", "opens_process", "cover"])
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    start = snapshot_state(D.be)
    with LocalDesktop() as desk:
        for c in a.cases:
            raised_case(desk, a.out) if c == "cover" else decoy_case(desk, c, a.out)
    end = D.diff_states(start, snapshot_state(D.be))
    print("left after all cases:", end["new_apps"], end["new_windows"], end["vanished"])


if __name__ == "__main__":
    main()
