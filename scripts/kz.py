"""Kiro's quick click: zoom_click at a 1280-shot point, confirm previews, save a shot. Controller: kiro."""
import sys, base64, os, time, json
from hcall import one
x, y = float(sys.argv[1]), float(sys.argv[2])
btn = sys.argv[3] if len(sys.argv) > 3 else "left"
c = one({"type": "zoom_click", "x": x, "y": y, "shot_width": 1280, "shot_height": 720, "shot": True, "button": btn})
if c.get("result") == "zoom_only":
    ax, ay = c["your_point"]
    c = one({"type": "click_in_zoom", "zoom": c["zoom"], "x": ax, "y": ay, "shot": True, "button": btn})
if c.get("result") == "needs_confirm":
    c = one({"type": "click_in_zoom", "zoom": c["zoom"], "confirm": True, "shot": True})
out = os.path.expanduser("~/.local/share/aimlayer-private/probe-20261124/kz-%s.png" % time.strftime("%H%M%S"))
if "shot" in c:
    open(out, "wb").write(base64.b64decode(c["shot"]["png_base64"]))
print(c.get("acted"), c.get("changed"), c.get("counted_as_miss"), c.get("clicked"), out if "shot" in c else c.get("reason"))
