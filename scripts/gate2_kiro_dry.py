"""Kiro's dry run of the Gate 2 task set (tests the harness and the do action end to end).

Controller = kiro, using only what Muse may use: do, focus_app, zoom/click_in_zoom, screenshots and
the marker keys. Aim Board buttons are located by their fill colour on a 0.5 screenshot (a script
Kiro wrote), so this run says nothing about finding targets by eye.

  PYTHONPATH=src python3 scripts/gate2_kiro_dry.py
"""
import base64
import io
import json
import sys
import time

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from hcall import call, one                      # noqa: E402
from PIL import Image                            # noqa: E402

from aimlayer.harness.aim_board import BUTTONS   # noqa: E402

START, DONE, FAIL = "186:1 186:0", "184:1 184:0", "185:1 185:0"
APP = {"calculator": "Calculator", "telegram": "Telegram", "nautilus": "Files", "aim_board": "Aim Board"}


def key(k):
    one({"type": "key", "keys": k})


def shot():
    r = call(op="screenshot", scale=0.5)["result"]
    return Image.open(io.BytesIO(base64.b64decode(r["png_base64"]))).convert("RGB")


def find_button(name):
    """Colour match inside the board only: the board's own background is a flat beige, and other
    windows can have the same grey as a button (dry run a: Grey was found in another window)."""
    rgb = next(tuple(int(c * 255) for c in b[5]) for b in BUTTONS if b[0] == name)
    im = shot()
    w, h = im.size
    px = im.load()
    beige = (237, 237, 230)
    bg = [(x, y) for y in range(0, h, 4) for x in range(0, w, 4)
          if max(abs(a - b) for a, b in zip(px[x, y], beige)) <= 3]
    if not bg:
        return None
    x0, x1 = min(p[0] for p in bg), max(p[0] for p in bg)
    y0, y1 = min(p[1] for p in bg), max(p[1] for p in bg)
    # largest 4-connected blob within 10 of the colour (dry run c: anti-aliased letters hit the same
    # grey; dry run d: template.find_blobs' tolerance 40 merged Grey with Plum)
    todo = {(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)
            if max(abs(a - b) for a, b in zip(px[x, y], rgb)) <= 10}
    best = []
    while todo:
        stack = [todo.pop()]
        blob = list(stack)
        while stack:
            x, y = stack.pop()
            for nb in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if nb in todo:
                    todo.remove(nb)
                    stack.append(nb)
                    blob.append(nb)
        if len(blob) > len(best):
            best = blob
    if not best:
        return None
    return sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best)


def do(req):
    r = one(dict(req, type="do"))
    brief = {k: r.get(k) for k in ("result", "route", "reason", "attempts_used", "refocused_first")}
    brief["cleanup"] = (r.get("cleanup") or {}).get("cleanup")
    print("   do", json.dumps(brief, ensure_ascii=False))
    if r.get("result") == "needs_choice" and r.get("marks"):
        c = one({"type": "click_in_zoom", "zoom": r["zoom"], "mark": r["marks"][0]["n"]})
        print("   click_in_zoom", c.get("clicked"), c.get("changed"))
        r["result"] = "clicked_by_choice"
    return r


def screenshot_task(name):
    one({"type": "focus_app", "app": "aim_board", "search": "Aim Board"})
    time.sleep(1.0)
    for attempt in (1, 2):
        p = find_button(name)
        if p is None:
            return False
        r = do({"app": "aim_board", "search": "Aim Board", "near": {"x": p[0], "y": p[1], "shot_width": 1280,
                "shot_height": 720}, "expect": {"name_contains": "Last pressed: %s" % name}})
        if r.get("result") == "done":
            return True
        if r.get("result") in ("refused", "stopped"):
            return False
        time.sleep(1.5)                       # re-measure on a fresh screenshot before attempt 2
    return False


def named(app, name, expect, role=None):
    req = {"app": app, "search": APP[app], "name": name, "expect": expect}
    if role:
        req["role"] = role
    return do(req).get("result") == "done"


PLAN = [
    ("A1", lambda: named("calculator", "9", {"role": "text", "text": "9"})),
    ("S1", lambda: screenshot_task("Red")),
    ("F1", lambda: named("telegram", "Search messages", {"name": "Search by date"})),
    ("F2", lambda: named("telegram", "Search by date", {"name": "Select days"})),
    # the X was measured by Kiro on a 0.5 screenshot (Telegram window not moved since)
    ("S2", lambda: do({"app": "telegram", "search": "Telegram", "near": {"x": 579, "y": 241, "shot_width": 1280,
                       "shot_height": 720}, "expect": {"name": "Search by date", "gone": True}}).get("result") == "done"),
    ("S3", lambda: screenshot_task("Blue")),
    ("A2", lambda: named("calculator", "5", {"role": "text", "text": "95"})),
    ("S4", lambda: screenshot_task("Gold")),
    ("F3", lambda: named("telegram", "Info", {"name": "Close panel"})),
    ("S5", lambda: screenshot_task("Green")),
    ("A3", lambda: named("nautilus", "Home Home", {"window_title_contains": "Home"}, role="button")),
    ("F4", lambda: named("telegram", "Close panel", {"name": "Close panel", "gone": True})),
    ("S6", lambda: screenshot_task("Plum")),
    ("A4", lambda: named("nautilus", "Search Current Folder", {"name": "Search Current Folder", "state": "pressed"},
                         role="toggle button")),
    ("S7", lambda: screenshot_task("Grey")),
]

for tid, fn in PLAN:
    print(tid, time.strftime("%H:%M:%S"))
    key(START)
    time.sleep(5)
    ok = fn()
    time.sleep(0.5)
    key(DONE if ok else FAIL)
    print("  claim", "done" if ok else "failed")
    time.sleep(3)
