"""Screenshot fallback in two calls: zoom (get a full-resolution crop around a point) and
click_in_zoom (click a point measured inside that crop). The helper does the coordinate maths,
clicks, and checks by itself whether the window reacted, so the controller needs no extra
full screenshot to see what happened.

Rules enforced here (see .kiro/steering/honesty-and-retry-rules.md):
- a click must come from a zoom; each zoom allows one click (a second try needs a fresh zoom);
- after two clicks at the same spot (within SPOT_PX) with no reaction, a third is refused;
- "changed" means the window reacted somehow. It is not proof of success: verified stays "none".

Self-contained (stdlib + Pillow) so the GUI helper can load it as is. The helper injects
capture (full physical PNG), click (physical x, y, button) and signature (AT-SPI lines of the
active window, or None).
"""
from __future__ import annotations

import base64
import io
import threading
import time

ZOOM_W, ZOOM_H = 320, 220
MIN_SIDE, MAX_SIDE = 80, 800
ZOOM_TTL_S = 120.0
KEEP_ZOOMS = 4
SPOT_PX = 15
MAX_QUIET_CLICKS = 2
SETTLE_S = 0.5
PIXEL_CHANGE = 0.004       # share of pixels that must differ for "the picture changed"
SCREEN_CHANGE = 0.002      # same, for the whole screen at 1/8 size
TOP_BAR_PX = 40            # GNOME top bar (clock) is ignored in the whole-screen comparison
SMALL = 8
BUTTONS = ("left", "right", "double")


class ZoomError(Exception):
    """Bad request."""


def _png_to_image(data):
    from PIL import Image
    return Image.open(io.BytesIO(data)).convert("RGB")


def _image_to_png(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def pixel_change(png_a, png_b, threshold=24):
    """Share of pixels whose largest channel difference is above threshold."""
    from PIL import ImageChops
    a, b = _png_to_image(png_a), _png_to_image(png_b)
    if a.size != b.size:
        return 1.0
    diff = ImageChops.difference(a, b).convert("L")
    hist = diff.histogram()
    changed = sum(hist[threshold + 1:])
    return changed / float(a.size[0] * a.size[1])


def screen_small(png):
    """Whole screen at 1/SMALL size without the top bar, as PNG, for a cheap before/after test."""
    from PIL import Image
    im = _png_to_image(png)
    w, h = im.size
    im = im.crop((0, TOP_BAR_PX, w, h)).resize((max(1, w // SMALL), max(1, (h - TOP_BAR_PX) // SMALL)),
                                                Image.BILINEAR)
    return _image_to_png(im)


def clamp_region(cx, cy, w, h, pw, ph):
    w, h = min(w, pw), min(h, ph)
    x = int(round(cx - w / 2.0))
    y = int(round(cy - h / 2.0))
    x = max(0, min(x, pw - w))
    y = max(0, min(y, ph - h))
    return x, y, w, h


def _window_of(signature):
    """{"app", "title"} from the "app ..." and "window ..." lines of a signature, or None."""
    if not signature:
        return None
    out = {}
    for line in signature:
        if line.startswith("app "):
            out["app"] = line[4:]
        elif line.startswith("window "):
            out["title"] = line[7:]
    return out or None


class ZoomRoute:
    def __init__(self, capture, click, signature=None, clock=time.monotonic, sleep=time.sleep,
                 change=pixel_change):
        self._capture = capture
        self._click = click
        self._signature = signature or (lambda: None)
        self._clock = clock
        self._sleep = sleep
        self._change = change
        self._lock = threading.Lock()
        self._zooms = {}          # id -> dict(region, png, at, used)
        self._order = []
        self._next = 1
        self._quiet = []          # [x, y, n]: spots where clicks caused no reaction

    def _crop(self, full_png, region):
        im = _png_to_image(full_png)
        x, y, w, h = region
        return _image_to_png(im.crop((x, y, x + w, y + h))), im.size

    # ---- zoom
    def zoom(self, req):
        for k in ("x", "y", "shot_width", "shot_height"):
            if type(req.get(k)) not in (int, float):
                raise ZoomError("zoom needs x, y and shot_width, shot_height (the size of the image "
                                "the point was taken from)")
        if req["shot_width"] <= 0 or req["shot_height"] <= 0:
            raise ZoomError("shot_width and shot_height must be positive")
        w = req.get("w", ZOOM_W)
        h = req.get("h", ZOOM_H)
        if type(w) is not int or type(h) is not int or not (MIN_SIDE <= w <= MAX_SIDE and MIN_SIDE <= h <= MAX_SIDE):
            raise ZoomError("w and h must be integers %d..%d" % (MIN_SIDE, MAX_SIDE))
        with self._lock:
            full = self._capture()
            im = _png_to_image(full)
            pw, ph = im.size
            cx = req["x"] * pw / float(req["shot_width"])
            cy = req["y"] * ph / float(req["shot_height"])
            region = clamp_region(cx, cy, w, h, pw, ph)
            x, y, rw, rh = region
            png = _image_to_png(im.crop((x, y, x + rw, y + rh)))
            zid = "z%d" % self._next
            self._next += 1
            self._zooms[zid] = {"region": region, "png": png, "at": self._clock(), "used": False,
                                "screen": screen_small(full)}
            self._order.append(zid)
            while len(self._order) > KEEP_ZOOMS:
                self._zooms.pop(self._order.pop(0), None)
            return {"op": "zoom", "route": "screenshot", "zoom": zid,
                    "region": {"x": x, "y": y, "w": rw, "h": rh},
                    "physical_width": pw, "physical_height": ph,
                    "png_base64": base64.b64encode(png).decode("ascii"), "width": rw, "height": rh,
                    "note": "measure the target centre in this image's pixels and call click_in_zoom"}

    # ---- click
    def click_in_zoom(self, req):
        zid = req.get("zoom")
        button = req.get("button", "left")
        if button not in BUTTONS:
            raise ZoomError("button must be left|right|double")
        if type(req.get("x")) not in (int, float) or type(req.get("y")) not in (int, float):
            raise ZoomError("click_in_zoom needs x, y inside the zoom image")
        with self._lock:
            z = self._zooms.get(zid)
            if z is None:
                return self._refuse("unknown_zoom", "zoom first; only the last %d zooms are kept" % KEEP_ZOOMS)
            if z["used"]:
                return self._refuse("zoom_used", "each zoom allows one click; zoom again to re-measure")
            if self._clock() - z["at"] > ZOOM_TTL_S:
                return self._refuse("zoom_stale", "zoom is older than %d s; zoom again" % ZOOM_TTL_S)
            x0, y0, w, h = z["region"]
            if not (0 <= req["x"] < w and 0 <= req["y"] < h):
                return self._refuse("outside_zoom", "the point is outside the %dx%d zoom image" % (w, h))
            px, py = int(round(x0 + req["x"])), int(round(y0 + req["y"]))
            spot = self._spot(px, py)
            if spot is not None and spot[2] >= MAX_QUIET_CLICKS:
                return self._refuse("two_quiet_clicks_here",
                                    "two clicks here caused no reaction; stop and report, or try "
                                    "another way", clicked=None, at=[px, py])
            z["used"] = True
            before = self._signature()
            self._click(px, py, button)
            self._sleep(SETTLE_S)
            after_full = self._capture()
            after_png, _ = self._crop(after_full, z["region"])
            after = self._signature()
            seen = []
            tree_diff = None
            if before is not None and after is not None and before != after:
                seen.append("atspi")
                tree_diff = {"added": sorted(after - before)[:10], "removed": sorted(before - after)[:10]}
            share = self._change(z["png"], after_png)
            if share > PIXEL_CHANGE:
                seen.append("pixels")
            elif self._change(z["screen"], screen_small(after_full)) > SCREEN_CHANGE:
                seen.append("screen")          # something changed outside the zoom area
            changed = bool(seen)
            n_quiet = self._record(px, py, changed)
            w_before, w_after = _window_of(before), _window_of(after)
            out = {"op": "click_in_zoom", "route": "screenshot", "acted": True, "zoom": zid,
                   "button": button, "clicked": [px, py], "changed": changed, "change_seen_in": seen,
                   "pixels_changed": round(share, 4), "quiet_clicks_here": n_quiet,
                   "verified": "none",
                   "after": {"png_base64": base64.b64encode(after_png).decode("ascii"),
                             "region": {"x": x0, "y": y0, "w": w, "h": h}},
                   "note": "changed means the window reacted, not that the right thing happened; "
                           "confirm with a11y_observe or the after image"}
            if tree_diff:
                out["tree_diff"] = tree_diff
            if w_before or w_after:
                out["window_before"], out["window_after"] = w_before, w_after
                moved = bool(w_before and w_after and w_before.get("app") != w_after.get("app"))
                out["focus_moved_to_other_app"] = moved
                if moved:
                    out["warning"] = ("the click gave focus to another app (%s): it may have landed on "
                                      "a window behind the target" % w_after.get("app"))
            return out

    def _refuse(self, reason, detail, **extra):
        out = {"op": "click_in_zoom", "route": "refused", "acted": False, "reason": reason,
               "detail": detail}
        out.update(extra)
        return out

    def _spot(self, px, py):
        for s in self._quiet:
            if abs(s[0] - px) <= SPOT_PX and abs(s[1] - py) <= SPOT_PX:
                return s
        return None

    def _record(self, px, py, changed):
        s = self._spot(px, py)
        if changed:
            if s is not None:
                self._quiet.remove(s)
            return 0
        if s is None:
            s = [px, py, 0]
            self._quiet.append(s)
        s[2] += 1
        return s[2]
