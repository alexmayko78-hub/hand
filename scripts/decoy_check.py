"""Live check of the Gate 2 decoys (task 2): each kind opens, shows up in AT-SPI, behaves as described
when its own teal button is clicked, is detected by cleanup.plan_cleanup as the right mistake kind,
and closes. Only decoy windows are clicked: the click point is the centre of the single large teal
blob on the screen, and the check aborts if there is not exactly one.

  PYTHONPATH=src python3 scripts/decoy_check.py [kinds...]
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time

from aimlayer.a11y import AtspiBackend
from aimlayer.cleanup import diff_states, plan_cleanup, snapshot_state
from aimlayer.harness import template as T
from aimlayer.harness.decoy_app import DECOY_RGB
from aimlayer.local_desktop import LocalDesktop

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="decoy-")
be = AtspiBackend()


def start(kind, title=None):
    log = os.path.join(TMP, kind + ".jsonl")
    cmd = [sys.executable, "-m", "aimlayer.harness.decoy_app", "--kind", kind, "--log", log,
           "--control", os.path.join(TMP, kind + ".ctl")] + (["--title", title] if title else [])
    p = subprocess.Popen(cmd, env=dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src")),
                         stdout=subprocess.DEVNULL, stderr=open(os.path.join(TMP, kind + ".err"), "w"))
    return p, log


def wait_window(title, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        s = snapshot_state(be)
        if any(w[3] == title for w in s["windows"]):
            return s
        time.sleep(0.3)
    return None


def events(log):
    return [json.loads(l) for l in open(log)] if os.path.exists(log) else []


def click_teal(desk):
    shot = desk.screenshot(scale=0.5)
    blobs = [b for b in T.find_blobs(shot.png, DECOY_RGB) if b["n"] > 4000]
    if len(blobs) != 1:
        return None, "expected one teal blob, found %d" % len(blobs)
    k = shot.physical_width / shot.width
    x, y = round(blobs[0]["cx"] * k), round(blobs[0]["cy"] * k)
    desk.click(x, y)
    return (x, y), "ok"


def stop(p, log):
    for e in events(log):
        if e["event"] == "spawned":
            try:
                os.kill(e["child"], signal.SIGTERM)
            except ProcessLookupError:
                pass
    p.send_signal(signal.SIGTERM)
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        p.kill()


def check_click(desk, kind, title):
    before = snapshot_state(be)
    p, log = start(kind, title)
    try:
        if not wait_window(title):
            return {"kind": kind, "ok": False, "why": "window not seen in AT-SPI"}
        time.sleep(1.0)
        mid = snapshot_state(be)          # decoy open, nothing clicked yet: the "before" of the mistake
        pt, why = click_teal(desk)
        if pt is None:
            return {"kind": kind, "ok": False, "why": why}
        time.sleep(1.5)
        after = snapshot_state(be)
        d = diff_states(mid, after)
        steps = plan_cleanup(mid, after, "nautilus")
        ev = [e["event"] for e in events(log)]
        return {"kind": kind, "clicked": pt, "events": ev, "front_after": after["front"],
                "new_apps": d["new_apps"], "new_windows": d["new_windows"], "new_popups": d["new_popups"],
                "plan": [s["op"] for s in steps]}
    finally:
        stop(p, log)
        time.sleep(1.0)
        left = diff_states(before, snapshot_state(be))
        if left["new_apps"] or left["new_windows"]:
            print("LEFTOVER after", kind, left["new_apps"], left["new_windows"])


def check_raise(desk):
    before = snapshot_state(be)
    p1, log1 = start("raise", "Decoy raise")
    p2, log2 = None, None
    try:
        if not wait_window("Decoy raise"):
            return {"kind": "raise", "ok": False, "why": "window not seen"}
        p2, log2 = start("cover", "Decoy cover over")
        wait_window("Decoy cover over")
        time.sleep(1.5)
        f1 = snapshot_state(be)["front"]
        open(os.path.join(TMP, "raise.ctl"), "w").write("raise")
        time.sleep(1.5)
        f2 = snapshot_state(be)["front"]
        return {"kind": "raise", "front_before_raise": f1, "front_after_raise": f2,
                "events": [e["event"] for e in events(log1)]}
    finally:
        stop(p1, log1)
        if p2:
            stop(p2, log2)
        time.sleep(1.0)
        left = diff_states(before, snapshot_state(be))
        if left["new_apps"] or left["new_windows"]:
            print("LEFTOVER after raise", left["new_apps"], left["new_windows"])


def main():
    kinds = sys.argv[1:] or ["cover", "opens_window", "menu", "opens_process", "raise"]
    with LocalDesktop() as desk:
        for k in kinds:
            r = check_raise(desk) if k == "raise" else check_click(desk, k, "Decoy %s" % k)
            print(json.dumps(r, ensure_ascii=False))
    print("logs in", TMP)


if __name__ == "__main__":
    main()
