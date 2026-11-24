"""Kiro's screenshot-click probe on real apps (controller: kiro). Every call is logged.

  python3 scripts/probe.py shot                 # full screen, saved at 1280 wide + physical
  python3 scripts/probe.py zoom X Y [W H]       # X, Y on the last 1280-wide shot
  python3 scripts/probe.py click ZID mark N     # or: click ZID xy X Y
  python3 scripts/probe.py crop X Y W H         # physical crop for checking a result

Images and the log go to ~/.local/share/aimlayer-private/probe-<date>/ (not in the repo).
"""
import base64
import io
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from hcall import call, one  # noqa: E402

OUT = os.path.expanduser("~/.local/share/aimlayer-private/probe-%s" % time.strftime("%Y%m%d"))
os.makedirs(OUT, exist_ok=True)
LOG = os.path.join(OUT, "log.jsonl")


def _n():
    p = os.path.join(OUT, "counter")
    n = int(open(p).read()) + 1 if os.path.exists(p) else 1
    open(p, "w").write(str(n))
    return n


def _save(name, b64):
    p = os.path.join(OUT, name)
    open(p, "wb").write(base64.b64decode(b64))
    return p


def _log(rec):
    rec["t"] = time.strftime("%H:%M:%S")
    with open(LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


def shot():
    from PIL import Image
    n = _n()
    r = call(op="screenshot", scale=1.0)["result"]
    full = _save("%03d-full.png" % n, r["png_base64"])
    im = Image.open(full)
    small = im.resize((1280, int(im.size[1] * 1280 / im.size[0])), Image.LANCZOS)
    sp = os.path.join(OUT, "%03d-shot1280.png" % n)
    small.save(sp)
    open(os.path.join(OUT, "last_shot"), "w").write(json.dumps({"w": small.size[0], "h": small.size[1]}))
    _log({"step": "shot", "n": n, "full": full, "small": sp, "physical": im.size})
    print(sp, im.size)


def zoom(x, y, w=None, h=None):
    s = json.load(open(os.path.join(OUT, "last_shot")))
    a = {"type": "zoom", "x": x, "y": y, "shot_width": s["w"], "shot_height": s["h"]}
    if w:
        a["w"], a["h"] = w, h
    r = one(a)
    if "png_base64" not in r:
        print(json.dumps(r)[:600]); return
    n = _n()
    p = _save("%03d-%s.png" % (n, r["zoom"]), r.pop("png_base64"))
    _log({"step": "zoom", "n": n, "req": a, "zoom": r["zoom"], "region": r["region"], "marks": r["marks"], "img": p})
    print(p, r["zoom"], r["region"])
    for m in r["marks"][:12]:
        print("  mark", m)


def click(zid, kind, *v):
    a = {"type": "click_in_zoom", "zoom": zid}
    if kind == "mark":
        a["mark"] = int(v[0])
    elif kind == "confirm":
        a["confirm"] = True
        v = ()
    else:
        a["x"], a["y"] = int(v[0]), int(v[1])
    if len(v) > (1 if kind == "mark" else 2):
        a["button"] = v[-1]
    if os.environ.get("PROBE_SHOT"):
        a["shot"] = True
    r = one(a)
    n = _n()
    if "shot" in r:
        r["shot_img"] = _save("%03d-shot-%s.png" % (n, zid), r.pop("shot")["png_base64"])
    after = r.pop("after", None)
    if after and "png_base64" in after:
        r["after_img"] = _save("%03d-after-%s.png" % (n, zid), after["png_base64"])
    for k in ("preview_png_base64", "closeup_png_base64"):
        if k in r:
            r[k[:-11]] = _save("%03d-%s-%s.png" % (n, k[:-11], zid), r.pop(k))
    _log({"step": "click", "n": n, "req": a, "res": r})
    print(json.dumps(r, indent=1)[:1500])


def crop(x, y, w, h):
    n = _n()
    r = call(op="screenshot", region={"x": x, "y": y, "w": w, "h": h})["result"]
    p = _save("%03d-crop.png" % n, r["png_base64"])
    _log({"step": "crop", "n": n, "region": [x, y, w, h], "img": p})
    print(p)


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "shot":
        shot()
    elif cmd == "zoom":
        zoom(*[int(a) for a in args])
    elif cmd == "click":
        click(*args)
    elif cmd == "crop":
        crop(*[int(a) for a in args])
