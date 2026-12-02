"""Screenshot fallback in two calls: zoom (get a full-resolution crop around a point) and
click_in_zoom (click a point measured inside that crop). The helper does the coordinate maths,
clicks, and checks by itself whether the window reacted, so the controller needs no extra
full screenshot to see what happened.

Rules enforced here (see .kiro/steering/honesty-and-retry-rules.md):
- a click must come from a zoom; each zoom allows one click (a second try needs a fresh zoom);
- after two missed clicks at the same spot (within SPOT_PX), a third is refused;
- after a miss, clicking the very same point again (within SAME_PX) is refused: re-measure first;
- a click that hands focus to another app counts as a miss, even though the screen changed
  (run G, 2026-11-21: five clicks hit the Chrome window behind Telegram and each "changed");
- "changed" means the window reacted somehow. It is not proof of success: verified stays "none".

Set-of-Mark: zoom also returns numbered candidate targets (marks.py) drawn on the image, and
click_in_zoom accepts {"mark": n}, so the controller picks a number instead of measuring pixels.

Self-contained (stdlib + Pillow, plus marks.py next to it) so the GUI helper can load it as is. The helper injects
capture (full physical PNG), click (physical x, y, button) and signature (AT-SPI lines of the
active window, or None).
"""
from __future__ import annotations

import base64
import io
import secrets
import threading
import time

ZOOM_W, ZOOM_H = 320, 220
MIN_SIDE, MAX_SIDE = 80, 800
ZOOM_TTL_S = 300.0        # 120 s expired a zoom before a careful controller answered (2026-11-22)
KEEP_ZOOMS = 4
KEEP_SHOTS = 4
MAX_SERIES = 16           # most clicks one click_series may do
SPOT_PX = 15
SAME_PX = 3
MAX_QUIET_CLICKS = 2
QUIET_TTL_S = 600.0        # a locked spot is forgotten 10 minutes after its last miss
SETTLE_S = 0.5
SLOW_WAITS = (0.5, 1.0, 1.0)   # look again this much later when nothing changed yet (3 s in all):
                               # Upscayl's file dialog took longer than 0.5 s (probe 2026-11-23)
NEAR_MIN_PX = 12           # this many changed pixels next to the click count as a reaction, and ...
CROP_MIN_PX = 30           # ... this many anywhere in the zoom area: a slider handle moving 1-2 px,
                           # a selected GRC port or a new loop icon changed fewer pixels than the
                           # shares above and were called misses (Gate 4, 2026-11-23)
HOVER_S = 0.15
TOOLTIP_FADE_S = 0.3       # GTK and Shell tooltips fade out within this after the pointer leaves
SNAP_PX = 8                # a point this close to one box (and clearly closer than to any other) ...
SNAP_MARGIN = 3            # ... by this many px is moved to that box's centre in the preview:
                           # Gate 7 P3, a point between two key rows; P7, a point off "=" (v24)
CONFIRM_PX = 20            # targets smaller than this (mark box) need a confirmed preview first,
                           # as do points outside every mark and second attempts (Gate 4: misread
                           # marks and points measured on the full screenshot, 2026-11-23)
CLOSEUP_HALF, CLOSEUP_SCALE = 24, 4
AIM_SLACK = 16             # px around a mark within which the zoom's own aim still counts as "at" it;
                           # 6 px sent 17 of 35 Gate 6 previews for one-line text rows whose aim was
                           # a few px above or below (v19). A wrong row in a list is caught by the
                           # look-alike rule below instead.
LOOKALIKE_PX = 3           # marks of the same height (this close) ...
LOOKALIKE_ALIGN = 6        # ... with left edges (rows) or centre lines (icon rows) this close ...
LOOKALIKE_GAP = 3.0        # ... and no farther than this many box heights/widths apart are look-alikes:
                           # menu rows, list rows, a row of round buttons. Clicking the neighbour is
                           # the easy mistake there (Restart instead of Power Off), so it is previewed.
LOOKALIKE_MAX_PX = 30      # only for boxes whose shorter side is under this: on big buttons the
                           # cross adds little and every keypad click would cost a preview
SHOT_SCALES = (0.25, 1.0)  # allowed range for the screenshot attached to a click ("shot")
PIXEL_CHANGE = 0.004       # share of pixels that must differ for "the picture changed"
PATCH = 48                 # side of the square around the click point that is compared on its own
PATCH_CHANGE = 0.05        # a 12 px square changing colour is 6 % of a 48 px patch
SCREEN_CHANGE = 0.002      # same, for the whole screen at 1/8 size
TOP_BAR_PX = 40            # GNOME top bar (clock) is ignored in the whole-screen comparison
DOCK_PX = 72               # Ubuntu Dock on the left edge (66 physical px wide here)
SMALL = 8
BUTTONS = ("left", "right", "double")


try:
    from . import marks as _marks           # in the repo package
except ImportError:                          # copied next to the GUI helper
    import aimlayer_marks as _marks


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


def _crop_png(png, box):
    return _image_to_png(_png_to_image(png).crop(box))


def screen_small(png):
    """Whole screen at 1/SMALL size without the top bar, as PNG, for a cheap before/after test."""
    from PIL import Image
    im = _png_to_image(png)
    w, h = im.size
    im = im.crop((0, TOP_BAR_PX, w, h)).resize((max(1, w // SMALL), max(1, (h - TOP_BAR_PX) // SMALL)),
                                                Image.BILINEAR)
    return _image_to_png(im)


def _draw_cross(d, x, y, r=7):
    for c, wid in (((255, 255, 255), 3), ((230, 0, 0), 1)):
        d.line((x - r, y, x - 2, y), fill=c, width=wid)
        d.line((x + 2, y, x + r, y), fill=c, width=wid)
        d.line((x, y - r, x, y - 2), fill=c, width=wid)
        d.line((x, y + 2, x, y + r), fill=c, width=wid)


def _crosshair(png, x, y):
    """PNG with a red cross (white outline) around point x, y; the centre pixel stays visible."""
    from PIL import ImageDraw
    im = _png_to_image(png)
    _draw_cross(ImageDraw.Draw(im), int(round(x)), int(round(y)))
    return _image_to_png(im)


def _closeup(png, x, y, half=CLOSEUP_HALF, scale=CLOSEUP_SCALE):
    """A small square around x, y, enlarged, with the cross at the point."""
    from PIL import Image, ImageDraw
    im = _png_to_image(png)
    x, y = int(round(x)), int(round(y))
    box = (max(0, x - half), max(0, y - half), min(im.size[0], x + half), min(im.size[1], y + half))
    c = im.crop(box).resize(((box[2] - box[0]) * scale, (box[3] - box[1]) * scale), Image.NEAREST)
    cx, cy = (x - box[0]) * scale + scale // 2, (y - box[1]) * scale + scale // 2
    _draw_cross(ImageDraw.Draw(c), cx, cy, r=14)
    return _image_to_png(c)


def _lookalikes(box, marks):
    """Other marks that look like box and sit next to it: rows of a menu or list (same height, left
    edges aligned, stacked) or a row of buttons (same size, centres on one line)."""
    out = []
    for m in marks:
        if m is box or m.get("n") == box.get("n") or abs(m["h"] - box["h"]) > LOOKALIKE_PX:
            continue
        bcx, bcy = box["x"] + box["w"] / 2.0, box["y"] + box["h"] / 2.0
        mcx, mcy = m["x"] + m["w"] / 2.0, m["y"] + m["h"] / 2.0
        rows = abs(m["x"] - box["x"]) <= LOOKALIKE_ALIGN and 0 < abs(mcy - bcy) <= LOOKALIKE_GAP * max(box["h"], m["h"])
        icons = (abs(m["w"] - box["w"]) <= LOOKALIKE_PX and abs(mcy - bcy) <= LOOKALIKE_ALIGN
                 and 0 < abs(mcx - bcx) <= LOOKALIKE_GAP * box["w"])
        if rows or icons:
            out.append(m)
    return out


def _target_key(app, target):
    """(app, target) normalised, or None when the controller did not name the target."""
    t = _norm(target) if isinstance(target, str) else ""
    return ((app or "").lower(), t) if t else None


def _edge_dist(m, x, y):
    """Distance in px from x, y to the nearest edge of box m (0 inside)."""
    dx = max(m["x"] - x, 0, x - (m["x"] + m["w"] - 1))
    dy = max(m["y"] - y, 0, y - (m["y"] + m["h"] - 1))
    return int(round((dx * dx + dy * dy) ** 0.5))


def _snap(marks, x, y):
    """(mark, []) when x, y lies within SNAP_PX of one box and clearly nearer to it than to any
    other; (None, [n, n2]) when two boxes are about as near (a point in the gap between them);
    (None, []) when no box is near."""
    near = sorted((_edge_dist(m, x, y), m["n"], m) for m in marks)
    near = [t for t in near if t[0] <= SNAP_PX]
    if not near:
        return None, []
    if len(near) == 1 or near[1][0] - near[0][0] >= SNAP_MARGIN:
        return near[0][2], []
    return None, [near[0][1], near[1][1]]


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


def _toplevels(signature):
    """{(app, title)} of all top-level windows listed in a signature ("toplevel app|title")."""
    return {tuple(l[9:].split("|", 1)) for l in (signature or ()) if l.startswith("toplevel ")}


SHELL_NAMES = ("gnome-shell", "shell", "dock", "top bar", "topbar", "panel")
READBACK_STATES = ("focused", "selected", "checked", "pressed", "expanded")


def _norm(s):
    return " ".join(str(s).replace("\u2026", "").replace("...", "").split()).lower()


def _line_name(line):
    """The accessible name of a signature line: its first quoted string."""
    parts = line.split('"')
    return _norm(parts[1]) if len(parts) > 2 else ""


def _same(t, name):
    name = _norm(name)
    return bool(t) and (t == name or (len(t) >= 3 and t in name))


def _readback(before, after, target=None):
    """What AT-SPI says the click did: controls that newly became focused, selected, checked,
    pressed or expanded, and the new window title. With target (the label the controller meant to
    click), match is True when that label is among them, False when others are and it is not,
    None otherwise: AT-SPI showed nothing (GNOME Shell menus, canvases) or the label was not found
    among the names it showed. Names only, never coordinates."""
    if before is None or after is None:
        return None
    added = _content(after) - _content(before)
    hot = sorted(l for l in added if l.endswith("]") and "[" in l
                 and any(st in l.rsplit("[", 1)[1] for st in READBACK_STATES))
    wb, wa = _window_of(before), _window_of(after)
    new_title = wa.get("title") if wa and wa != wb else None
    if not hot and not new_title:
        out = {"lines": [], "match": None}
    else:
        out = {"lines": hot[:6]}
        if new_title:
            out["window_title"] = new_title
        if target:
            t = _norm(target)
            names = [n for n in (_line_name(l) for l in hot) if n]
            if any(_same(t, n) for n in names) or (new_title and _same(t, new_title)):
                out["match"] = True
            else:
                # not found is not proof of a wrong click: controllers name targets in their own
                # words ("gear view options", "complex dropdown"); 14 of 15 such "wrong" results in
                # the Gate 6 rerun were right clicks. Only a human reading lines can say.
                out["match"] = None
    if target:
        out["target"] = str(target)
        out.setdefault("match", None)
    return out


def _content(signature):
    return frozenset(l for l in (signature or ()) if not l.startswith("toplevel ")) if signature else signature


class ZoomRoute:
    def __init__(self, capture, click, signature=None, clock=time.monotonic, sleep=time.sleep,
                 change=pixel_change, resyncs=False, move=None, park=None, shell_menu=None,
                 close_shell_menu=None):
        """resyncs: the click function re-homes the pointer before every click, so a miss at a
        correctly measured point can be landing noise; one retry at the same point is then
        allowed (the two-misses-per-spot cap still holds).
        shell_menu: optional, returns True while a GNOME Shell menu holds the pointer grab;
        close_shell_menu: optional, closes it (Escape to the Shell) and returns True when it is
        gone. With both, a click meant for an app closes an open Shell menu first: with the menu
        open, the first click only closes it (Gate 4, v13)."""
        self._resyncs = resyncs
        self._move = move          # optional: put the pointer on the point before the "before" picture
        self._park = park          # optional: move the pointer out of the way after the click, so its
                                   # tooltip does not cover the next target (v19)
        self._parked = False       # the pointer is where park put it (v24)
        self._shell_menu = shell_menu
        self._close_shell_menu = close_shell_menu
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
        self._shots = {}          # id -> (taken at, png): screenshots attached to clicks (v25)
        self._tmiss = {}          # (app, target) -> (misses, last miss time): per named target (v28)
        self._next_shot = 1
        self.last_click_at = None  # clock time of the last real click (v25, for claim evidence)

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
            if self._park is not None and not self._parked:
                # a tooltip under a resting pointer covered a list row in the zoom (Gate 6 P8):
                # take the picture with the pointer parked, after the tooltip has gone (v24)
                self._park()
                self._parked = True
                self._sleep(TOOLTIP_FADE_S)
            full = self._capture()
            im = _png_to_image(full)
            pw, ph = im.size
            cx = req["x"] * pw / float(req["shot_width"])
            cy = req["y"] * ph / float(req["shot_height"])
            region = clamp_region(cx, cy, w, h, pw, ph)
            x, y, rw, rh = region
            png = _image_to_png(im.crop((x, y, x + rw, y + rh)))
            zid = "z%d-%s" % (self._next, secrets.token_hex(8))   # not guessable (review 2026-11-26)
            self._next += 1
            want_marks = req.get("marks", True) is not False
            found = _marks.find_marks(png, aim=(cx - x, cy - y)) if want_marks else []
            self._zooms[zid] = {"region": region, "png": png, "at": self._clock(), "used": False,
                                "aim": (cx - x, cy - y),
                                "screen": screen_small(full), "marks": {m["n"]: m for m in found}}
            self._order.append(zid)
            while len(self._order) > KEEP_ZOOMS:
                self._zooms.pop(self._order.pop(0), None)
            shown = _marks.draw_marks(png, found) if found else png
            # the same image without boxes only when asked for: Muse rarely needs it, and every
            # image costs the controller time and tokens (v19)
            extra = {"clean_png_base64": base64.b64encode(png).decode("ascii")} \
                if found and req.get("clean") is True else {}
            return dict(extra, **{"op": "zoom", "route": "screenshot", "zoom": zid,
                    "region": {"x": x, "y": y, "w": rw, "h": rh},
                    "physical_width": pw, "physical_height": ph,
                    "png_base64": base64.b64encode(shown).decode("ascii"), "width": rw, "height": rh,
                    "marks": [{k: m[k] for k in ("n", "cx", "cy", "w", "h")} for m in found],
                    "your_point": [int(round(cx - x)), int(round(cy - y))],
                    "shifted": abs(cx - x - rw / 2.0) > 1 or abs(cy - y - rh / 2.0) > 1,
                    "note": ("numbered boxes are candidate targets, nearest to your point first "
                             "(ask with \"clean\": true for the same image without boxes); "
                             "call click_in_zoom with {\"mark\": n} for the one that is your target, "
                             "or with x, y if none fits") if found else
                            "measure the target centre in this image's pixels and call click_in_zoom"})

    # ---- click
    # ---- zoom and click in one call
    def zoom_click(self, req):
        """Zoom at the controller's point and, when that point lies inside a numbered box that
        needs no preview (big enough, no look-alike neighbours, not a second try), click the
        box at once: one call instead of zoom + click_in_zoom (v22). Otherwise nothing is
        clicked and the answer is the zoom (or the preview), to be continued with click_in_zoom
        on the same zoom. All click_in_zoom rules hold: it is the same click."""
        z = self.zoom({k: req[k] for k in ("x", "y", "shot_width", "shot_height", "w", "h") if k in req})
        with self._lock:
            zz = self._zooms[z["zoom"]]
            (ax, ay), full = zz["aim"], list(zz["marks"].values())
        inside = [m for m in full if m["x"] <= ax < m["x"] + m["w"] and m["y"] <= ay < m["y"] + m["h"]]
        if not inside and _snap(full, ax, ay)[0] is not None:
            # just outside one box (a gap between keys): show where the click would go instead
            creq = {k: req[k] for k in ("button", "app", "target", "shot") if k in req}
            creq.update(zoom=z["zoom"], x=ax, y=ay)
            c = self.click_in_zoom(creq, snap=True)
            c["op"] = "zoom_click"
            c["zoom_region"] = z["region"]
            c["marks"] = z["marks"]
            c["note"] = "nothing was clicked yet (%s). " % c.get("reason") + c.get("note", c.get("detail", ""))
            return c
        if not inside:
            between = _snap(full, ax, ay)[1]
            if between:
                z = dict(z, snap={"between_marks": between})
            return dict(z, op="zoom_click", acted=False, result="zoom_only", reason="point_not_in_a_mark",
                        note="nothing was clicked: your point is in no numbered box. Pick a mark or "
                             "measure x, y in this image and call click_in_zoom with this zoom")
        m = min(inside, key=lambda b: b["w"] * b["h"])
        creq = {k: req[k] for k in ("button", "app", "target", "shot", "preview", "closeup") if k in req}
        creq.update(zoom=z["zoom"], mark=m["n"])
        c = self.click_in_zoom(creq, keep_after=True)
        c["op"] = "zoom_click"
        c["zoom_region"] = z["region"]
        if c.get("result") == "needs_confirm":
            c["marks"] = z["marks"]
            c["note"] = ("nothing was clicked yet (%s). " % c["reason"]) + c["note"]
        return c

    def click_series(self, req):
        """Several clicks measured on one screenshot, done in order in one call (v26). Each step is
        a full zoom_click with all its rules. The series stops at the first step that does not end
        in a plain hit: nothing clicked (the point needs a preview or is in no box), a click counted
        as a miss, a warning, or another window coming to the front. The rest is not clicked, and
        the answer says where it stopped and hands back that step's zoom or preview, so the
        controller can go on with click_in_zoom. Use it when all targets are visible on the same
        screenshot and the screen stays put between them (keypads, rows of checkboxes); not when the
        next target only shows up after a click (a menu that opens)."""
        steps = req.get("steps")
        if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_SERIES:
            raise ZoomError("steps must be a list of 1..%d points" % MAX_SERIES)
        for k in ("shot_width", "shot_height"):
            if type(req.get(k)) not in (int, float):
                raise ZoomError("click_series needs shot_width and shot_height (the size of the image "
                                "all points were measured on)")
        self._check_shot(req.get("shot"))
        common = {k: req[k] for k in ("shot_width", "shot_height", "app", "w", "h") if k in req}
        # every step is checked before the first click: an error after some clicks would drop
        # their record (review 2026-11-26)
        for i, st in enumerate(steps):
            if not isinstance(st, dict) or type(st.get("x")) not in (int, float) or type(st.get("y")) not in (int, float):
                raise ZoomError("step %d needs x and y on the screenshot" % (i + 1))
            if st.get("button", "left") not in BUTTONS:
                raise ZoomError("step %d: button must be left|right|double" % (i + 1))
            if st.get("target") is not None and not isinstance(st.get("target"), str):
                raise ZoomError("step %d: target must be a string" % (i + 1))
        done, details, first_window = [], [], None
        stop = None
        for i, st in enumerate(steps):
            one = dict(common, x=st["x"], y=st["y"])
            for k in ("button", "target"):
                if k in st:
                    one[k] = st[k]
            try:
                c = self.zoom_click(one)
            except Exception as exc:                 # keep the record of the clicks already made
                done.append({"step": i + 1, "target": st.get("target"), "result": "error",
                             "stopped": "error", "detail": str(exc)})
                stop = "error"
                break
            details.append(c)
            label = ("refused" if c.get("route") == "refused" else
                     "missed" if c.get("acted") and c.get("counted_as_miss") else
                     "clicked" if c.get("acted") else c.get("result") or "not_clicked")
            row = {"step": i + 1, "target": st.get("target"), "result": label,
                   "clicked": c.get("clicked"), "mark": c.get("mark"), "target_box": c.get("target_box"),
                   "changed": c.get("changed"), "counted_as_miss": c.get("counted_as_miss")}
            wa = c.get("window_after")
            if first_window is None and c.get("window_before"):
                first_window = c["window_before"]
            if not c.get("acted"):
                stop = ("needs_confirm" if c.get("result") == "needs_confirm" else
                        c.get("reason") or c.get("result") or "not_clicked")
            elif c.get("counted_as_miss"):
                stop = "miss"
            elif c.get("warning"):
                stop = "warning"
            elif c.get("new_window") or (first_window and wa and wa != first_window):
                stop = "window_changed"
            if stop:
                row["stopped"] = stop
                for k in ("zoom", "reason", "warning", "snap", "png_base64", "preview_png_base64",
                          "closeup_png_base64", "marks", "your_point", "region", "after", "would_click",
                          "note", "detail", "shell_menu"):
                    if k in c:
                        row[k] = c[k]
            elif c.get("shell_menu"):
                row["shell_menu"] = c["shell_menu"]
            done.append(row)
            if stop:
                break
        clicked = sum(1 for r in done if r["result"] == "clicked")
        pressed = sum(1 for r in done if r["result"] in ("clicked", "missed"))
        out = {"op": "click_series", "route": "screenshot", "acted": pressed > 0, "steps_done": clicked,
               "clicks_made": pressed, "result": "stopped" if stop else "done",
               "_details": details,                  # for the helper's per-click audit; popped there
               "steps_total": len(steps), "stopped_at": done[-1]["step"] if stop else None,
               "stop_reason": stop, "steps": done, "verified": "none",
               "note": ("all %d steps clicked; check the result before you report" % len(steps)) if not stop else
                       ("stopped at step %d (%s); steps after it were not clicked. Continue that step with "
                        "click_in_zoom on its zoom, then send the rest again from a fresh screenshot"
                        % (done[-1]["step"], stop))}
        shot = req.get("shot")
        if shot:
            out["shot"] = self._shot(0.5 if shot is True else shot)
        return out

    @staticmethod
    def _check_shot(shot):
        if shot not in (None, False, True) and (type(shot) not in (int, float)
                                                or not SHOT_SCALES[0] <= shot <= SHOT_SCALES[1]):
            raise ZoomError("shot must be true or a scale %.2f..%.2f" % SHOT_SCALES)

    def click_in_zoom(self, req, confirmed=False, keep_after=False, snap=False):
        """confirmed: set by an internal caller that already checked the point (do: the
        controller's own near point lies inside mark 1). Never taken from the request.
        snap: set by zoom_click only. A point the controller measured in the zoom image itself is
        clicked as measured (after a preview), never moved: moving it made a small control next to
        a box unreachable (review 2026-11-26).
        keep_after: keep the after crop even when a shot comes along (zoom_click: the caller
        never saw the zoom)."""
        zid = req.get("zoom")
        if req.get("confirm") is True and req.get("mark") is None and req.get("x") is None:
            with self._lock:
                z = self._zooms.get(zid)
                pend = z.get("pending") if z else None
            if not pend:
                return self._refuse("nothing_to_confirm", "no preview is waiting for this zoom; "
                                    "call click_in_zoom with mark or x, y first")
            req = dict(req, x=pend["x"], y=pend["y"], button=pend["button"],
                       app=req.get("app") or pend.get("app"), _mark=pend.get("mark"),
                       shot=req.get("shot", pend.get("shot")), target=req.get("target") or pend.get("target"))
            req.pop("mark", None)
            confirmed = True
        button = req.get("button", "left")
        shot = req.get("shot")
        if shot is True:
            shot = 0.5
        if shot not in (None, False) and (type(shot) not in (int, float)
                                          or not SHOT_SCALES[0] <= shot <= SHOT_SCALES[1]):
            raise ZoomError("shot must be true or a scale %.2f..%.2f" % SHOT_SCALES)
        if button not in BUTTONS:
            raise ZoomError("button must be left|right|double")
        mark = req.get("mark")
        if mark is None and (type(req.get("x")) not in (int, float) or type(req.get("y")) not in (int, float)):
            raise ZoomError("click_in_zoom needs mark, or x and y inside the zoom image, or confirm")
        if mark is not None and type(mark) is not int:
            raise ZoomError("mark must be the integer shown on the zoom image")
        with self._lock:
            z = self._zooms.get(zid)
            if z is None:
                return self._refuse("unknown_zoom", "zoom first; only the last %d zooms are kept" % KEEP_ZOOMS)
            if mark is not None:
                m = z["marks"].get(mark)
                if m is None:
                    return self._refuse("unknown_mark", "zoom %s has no mark %d" % (zid, mark))
                req = dict(req, x=m["cx"], y=m["cy"])
            if z["used"]:
                return self._refuse("zoom_used", "each zoom allows one click; zoom again to re-measure")
            if self._clock() - z["at"] > ZOOM_TTL_S:
                return self._refuse("zoom_stale", "zoom is older than %d s; zoom again" % ZOOM_TTL_S)
            snapped = None
            if mark is None and not confirmed and self._box_at(z, req, None) is None:
                m, near = _snap(z["marks"].values(), req["x"], req["y"])
                if not snap:
                    m = None
                if m is not None:
                    snapped = {"from": [int(round(req["x"])), int(round(req["y"]))], "mark": m["n"]}
                    req = dict(req, x=m["cx"], y=m["cy"], _mark=m["n"])
                elif near:
                    snapped = {"between_marks": near}
            x0, y0, w, h = z["region"]
            if not (0 <= req["x"] < w and 0 <= req["y"] < h):
                return self._refuse("outside_zoom", "the point is outside the %dx%d zoom image" % (w, h))
            px, py = int(round(x0 + req["x"])), int(round(y0 + req["y"]))
            spot = self._spot(px, py)
            tkey = _target_key(req.get("app"), req.get("target"))
            if tkey is not None and self._target_misses(tkey) >= MAX_QUIET_CLICKS:
                # two misses on this named target, wherever they landed: a third click at a new
                # spot 15+ px away was still allowed before (owner rule: stop after two, 2026-11-27)
                return self._refuse("two_misses_on_target",
                                    "two clicks on %r missed; stop and report it as failed, or try "
                                    "another way (do, a key)" % req.get("target"), clicked=None, at=[px, py])
            miss_times = []
            if spot is not None and len(spot) > 4:
                miss_times.append(spot[4])
            if tkey in self._tmiss:
                miss_times.append(self._tmiss[tkey][1])
            if miss_times and z["at"] < max(miss_times):
                return self._refuse("zoom_before_miss",
                                    "this zoom was taken before the last miss here; zoom again so the "
                                    "second try is measured on a picture of the screen as it is now",
                                    clicked=None, at=[px, py])
            if spot is not None and spot[2] >= MAX_QUIET_CLICKS:
                return self._refuse("two_quiet_clicks_here",
                                    "two clicks here missed (no reaction, or focus went to another "
                                    "app); stop and report, or try another way", clicked=None, at=[px, py])
            same = 0 if spot is None else sum(1 for m in spot[3]
                                              if abs(m[0] - px) <= SAME_PX and abs(m[1] - py) <= SAME_PX)
            if same >= (2 if self._resyncs else 1):
                return self._refuse("same_point_after_miss",
                                    "this exact point already missed; measure the target again in "
                                    "the zoom image and click the new point", clicked=None, at=[px, py])
            why = None if confirmed else self._why_confirm(z, req, mark, spot)
            if snapped and "mark" in snapped and why != "second_attempt":
                why = "snapped_to_mark"        # a moved point is always shown before it is clicked
            if why:
                z["pending"] = {"x": req["x"], "y": req["y"], "button": button, "app": req.get("app"),
                                "mark": mark if mark is not None else req.get("_mark"),
                                "shot": req.get("shot"), "target": req.get("target")}
                lx, ly = int(round(req["x"])), int(round(req["y"]))
                tb = self._box_at(z, req, mark)
                # the 4x closeup only where pixels matter: small targets and second tries (v19)
                close = why in ("small_target", "second_attempt") or req.get("closeup") is True
                out = {"op": "click_in_zoom", "route": "screenshot", "acted": False,
                        "result": "needs_confirm", "reason": why, "zoom": zid, "mark": mark,
                        "target_box": [tb["w"], tb["h"]] if tb else None,
                        "would_click": [px, py], "point_in_zoom": [lx, ly],
                        "preview_png_base64": base64.b64encode(_crosshair(z["png"], lx, ly)).decode("ascii"),
                        "note": ("nothing was clicked. The red cross shows where the click would land%s. "
                                 "If it is on the target, call click_in_zoom with {\"zoom\": \"%s\", "
                                 "\"confirm\": true}; if not, send a corrected mark or x, y for the same "
                                 "zoom" % (" (closeup: %dx enlarged)" % CLOSEUP_SCALE if close else "", zid))}
                if snapped:
                    out["snap"] = snapped
                    out["note"] += (". Your point was in no box, %d px from mark %d: the cross was moved "
                                    "to its centre" % (_edge_dist(z["marks"][snapped["mark"]], *snapped["from"]),
                                                       snapped["mark"]) if "mark" in snapped else
                                    ". Your point is in the gap between marks %s: pick one of them"
                                    % " and ".join(str(n) for n in snapped["between_marks"]))
                if close:
                    out["closeup_png_base64"] = base64.b64encode(_closeup(z["png"], lx, ly)).decode("ascii")
                return out
            shell = self._close_menu_first(req.get("app"), px, py)
            if shell and shell.get("refused"):
                return self._refuse("shell_menu_open", shell["refused"], clicked=None, at=[px, py])
            z.pop("pending", None)
            z["used"] = True
            # The "before" picture is taken just before the click, with the pointer already on the
            # point when possible, so hover highlights and anything that changed since the zoom do
            # not count as the click's reaction.
            self._parked = False
            if self._move is not None:
                self._move(px, py)
                self._sleep(HOVER_S)
            pre_full = self._capture()
            pre = {"region": z["region"], "png": self._crop(pre_full, z["region"])[0],
                   "screen": screen_small(pre_full)}
            before = self._signature()
            self._click(px, py, button)
            self.last_click_at = self._clock()
            waited = 0.0
            try:
                for wait in (SETTLE_S,) + SLOW_WAITS:
                    self._sleep(wait)
                    waited += wait
                    after_full, after_png, after, seen, tree_diff, share, near = self._look(pre, before, px, py)
                    if seen:
                        break
            except Exception as exc:
                # the click happened; checking it failed. Record it as a miss that is unverified,
                # never drop it (Codex review 2026-11-27: one click, no audit row)
                self._record(px, py, False)
                self._record_target(tkey, False)
                return {"op": "click_in_zoom", "route": "screenshot", "acted": True, "zoom": zid,
                        "button": button, "clicked": [px, py], "mark": mark if mark is not None else req.get("_mark"),
                        "confirmed": bool(confirmed), "changed": None, "counted_as_miss": True,
                        "verified": "none", "check_failed": "%s: %s" % (type(exc).__name__, str(exc)[:200]),
                        "note": "the click was made but the after-picture failed; look before acting again"}
            changed = bool(seen)
            w_before, w_after = _window_of(before), _window_of(after)
            moved = bool(w_before and w_after and w_before.get("app") != w_after.get("app"))
            # Focus going to a window that was already open means the click landed behind the
            # target (run G). A window that only appeared now is the target's dialog (a file
            # chooser belongs to Nautilus): that is a reaction, not a miss.
            new_window = bool(moved and (w_after.get("app"), w_after.get("title")) not in _toplevels(before))
            # A click on the Dock or the top bar is meant to bring another app to the front, so a
            # raise there is the reaction, not a click behind the target (Gate 6: five Dock clicks
            # that switched to the right app were counted as misses and locked the Dock icon).
            # The same holds when the caller named the app that came to the front.
            want = req.get("app")
            shell_area = px < DOCK_PX or py < TOP_BAR_PX
            meant = bool(w_after and want and want.lower() in (w_after.get("app") or "").lower())
            raised_other = moved and not new_window and bool(_toplevels(before)) and not shell_area and not meant
            covered = bool(want and w_after and not new_window
                           and want.lower() not in (w_after.get("app") or "").lower())
            hit_target = changed and not raised_other and not covered
            n_quiet = self._record(px, py, hit_target)
            self._record_target(tkey, hit_target)
            tbox = self._box_at(z, req, mark if mark is not None else req.get("_mark"))
            out = {"op": "click_in_zoom", "route": "screenshot", "acted": True, "zoom": zid,
                   "button": button, "clicked": [px, py], "mark": mark if mark is not None else req.get("_mark"),
                   "confirmed": bool(confirmed), "changed": changed,
                   "target_box": [tbox["w"], tbox["h"]] if tbox else None, "change_seen_in": seen,
                   "pixels_changed": round(share, 4), "pixels_changed_near_click": round(near, 4),
                   "quiet_clicks_here": n_quiet, "waited_s": waited,
                   "counted_as_miss": not hit_target,
                   "verified": "none",
                   "after": {"png_base64": base64.b64encode(_crosshair(after_png, px - x0, py - y0)).decode("ascii"),
                             "cross_at": [px - x0, py - y0],
                             "region": {"x": x0, "y": y0, "w": w, "h": h}},
                   "note": "changed means the window reacted, not that the right thing happened; "
                           "the red cross on the after image is where the click landed"}
            if tree_diff:
                out["tree_diff"] = tree_diff
            if w_before or w_after:
                out["window_before"], out["window_after"] = w_before, w_after
                out["focus_moved_to_other_app"] = moved
                out["new_window"] = new_window
                if raised_other:
                    out["warning"] = ("the click raised another app's window that was already open "
                                      "(%s): it landed behind the target; counted as a miss"
                                      % w_after.get("app"))
                if covered:
                    out["warning"] = ("the click went to %s, not to %s: another window probably "
                                      "covers the target; counted as a miss. Bring %s to the front "
                                      "first" % (w_after.get("app"), want, want))
            rb = _readback(before, after, req.get("target"))
            if rb is not None:
                out["readback"] = rb            # for scoring; mouse-only runs hide it from the caller
            if shell:
                out["shell_menu"] = {k: v for k, v in shell.items() if k != "warning"}
                if shell.get("warning"):
                    out["warning"] = (out["warning"] + "; " if out.get("warning") else "") + shell["warning"]
            try:
                if self._park is not None:
                    self._park()
                    self._parked = True
                    out["pointer_parked"] = True
                if shot:
                    # the next look comes with this answer, saving the controller one call (v19)
                    out["shot"] = self._shot_locked(shot)
            except Exception as exc:
                out["shot_error"] = "%s: %s" % (type(exc).__name__, str(exc)[:200])
                shot = None
            if shot:
                if hit_target and not keep_after:   # the whole screen shows it; keep only the cross
                    out["after"].pop("png_base64")
                    out["note"] = ("changed means the window reacted, not that the right thing "
                                   "happened; shot is the whole screen after the click (the click "
                                   "landed at clicked, after.cross_at inside after.region)")
            return out

    def _close_menu_first(self, app, px, py):
        """Close an open GNOME Shell menu before a click meant for an app window, or say why not.
        None when no menu is open (or the helper cannot tell)."""
        if self._shell_menu is None:
            return None
        try:
            open_ = self._shell_menu()
        except Exception:
            open_ = None
        if not open_:
            return None
        if px < DOCK_PX or py < TOP_BAR_PX:
            return {"was_open": True, "closed": False, "why": "click on the top bar or the Dock"}
        want = (app or "").lower()
        # no check that the app has a window: while the Shell holds the grab, AT-SPI reports no
        # active window, so the signature is empty (live check 2026-11-25)
        if not want or want in SHELL_NAMES:
            # the target may be inside the menu itself (quick settings, Power Off...): leave it
            return {"was_open": True, "closed": False,
                    "why": "no app window named (app), so the target may be in the menu",
                    "warning": "a top-bar menu was open: if your target is not in that menu, this "
                               "click may only have closed it; check the shot"}
        closed = None if self._close_shell_menu is None else self._close_shell_menu()
        if closed is None:
            # not allowed here (mouse-only runs press no keys) or the state could not be read
            return {"was_open": True, "closed": False, "why": "not closed by the helper",
                    "warning": "a top-bar menu was open: this click may only have closed it; check the shot"}
        if closed:
            return {"was_open": True, "closed": True,
                    "note": "a top-bar menu was open; it was closed (Escape) before the click on %s" % app}
        return {"was_open": True, "closed": False,
                "refused": "a top-bar menu is open and did not close; nothing was clicked. Close it "
                           "or click inside it"}

    def _shot(self, scale):
        with self._lock:
            return self._shot_locked(scale)

    def _shot_locked(self, scale):
        from PIL import Image
        self._sleep(HOVER_S)                     # let a tooltip that was showing fade out
        taken = self._clock()                    # before the capture: never newer than the picture
        im = _png_to_image(self._capture())
        pw, ph = im.size
        w, h = max(1, int(round(pw * scale))), max(1, int(round(ph * scale)))
        if (w, h) != (pw, ph):
            im = im.resize((w, h), Image.LANCZOS)
        png = _image_to_png(im)
        sid = "s%d-%s" % (self._next_shot, secrets.token_hex(8))   # not guessable (review 2026-11-26)
        self._next_shot += 1
        self._shots[sid] = (taken, png)
        for old in sorted(self._shots, key=lambda k: self._shots[k][0])[:-KEEP_SHOTS]:
            self._shots.pop(old)
        return {"png_base64": base64.b64encode(png).decode("ascii"), "width": w, "height": h,
                "physical_width": pw, "physical_height": ph, "shot_id": sid}

    def note_act(self):
        """Called by the helper for every action that changes the screen outside this route (keys,
        typing, raw pointer moves and clicks, do, focus): evidence must be newer than it, and the
        pointer is no longer known to be parked (review 2026-11-26)."""
        with self._lock:
            self.last_click_at = self._clock()
            self._parked = False

    def evidence(self, ref):
        """(taken at, png) of a kept zoom ("z..") or click shot ("s.."), or None."""
        with self._lock:
            if ref in self._shots:
                return self._shots[ref]
            z = self._zooms.get(ref)
            return (z["at"], z["png"]) if z else None

    def _look(self, z, before, px, py):
        """Capture after a click and compare with the zoom: (full, crop, signature, seen, tree_diff,
        share, near). seen lists where a change was found: atspi, pixels or screen."""
        x0, y0, w, h = z["region"]
        after_full = self._capture()
        after_png, _ = self._crop(after_full, z["region"])
        after = self._signature()
        seen = []
        tree_diff = None
        cb, ca = _content(before), _content(after)
        if cb is not None and ca is not None and cb != ca:
            seen.append("atspi")
            tree_diff = {"added": sorted(ca - cb)[:10], "removed": sorted(cb - ca)[:10]}
        share = self._change(z["png"], after_png)
        lx, ly = px - x0, py - y0
        box = (max(0, lx - PATCH // 2), max(0, ly - PATCH // 2),
               min(w, lx + PATCH // 2), min(h, ly + PATCH // 2))
        near = self._change(_crop_png(z["png"], box), _crop_png(after_png, box))
        patch_area = (box[2] - box[0]) * (box[3] - box[1])
        if share > PIXEL_CHANGE or near > PATCH_CHANGE or near * patch_area >= NEAR_MIN_PX \
                or share * w * h >= CROP_MIN_PX:
            seen.append("pixels")
        elif self._change(z["screen"], screen_small(after_full)) > SCREEN_CHANGE:
            seen.append("screen")          # something changed outside the zoom area
        return after_full, after_png, after, seen, tree_diff, share, near

    def _box_at(self, z, req, mark):
        """The mark that is the target: the chosen one, or the smallest mark around x, y."""
        box = z["marks"].get(mark) if mark is not None else None
        if box is None:
            inside = [m for m in z["marks"].values()
                      if m["x"] <= req["x"] < m["x"] + m["w"] and m["y"] <= req["y"] < m["y"] + m["h"]]
            box = min(inside, key=lambda m: m["w"] * m["h"]) if inside else None
        return box

    def _why_confirm(self, z, req, mark, spot):
        """Reason a preview is needed before this click, or None."""
        if spot is not None and spot[2] >= 1:
            return "second_attempt"
        box = self._box_at(z, req, mark)
        if box is None:
            return "point_not_in_a_mark"
        aim = z.get("aim")
        if mark is not None and aim is not None and not (
                box["x"] - AIM_SLACK <= aim[0] < box["x"] + box["w"] + AIM_SLACK and
                box["y"] - AIM_SLACK <= aim[1] < box["y"] + box["h"] + AIM_SLACK):
            # the chosen number is not where the zoom was aimed: a misread number lands here
            # (Kiro picked mark 1 = "Remove Annotation" one row below "Properties", 2026-11-24)
            return "mark_away_from_your_point"
        if max(box["w"], box["h"]) < CONFIRM_PX:
            return "small_target"
        if req.get("preview") is True:
            return "asked"
        if min(box["w"], box["h"]) < LOOKALIKE_MAX_PX and _lookalikes(box, z["marks"].values()):
            return "lookalike_neighbours"
        return None

    def _refuse(self, reason, detail, **extra):
        out = {"op": "click_in_zoom", "route": "refused", "acted": False, "reason": reason,
               "detail": detail}
        out.update(extra)
        return out

    def _spot(self, px, py):
        now = self._clock()
        # a spot is forgotten QUIET_TTL_S after its last miss: the lock is for one target in one
        # task, not for the rest of the helper's life (Gate 6: a Dock icon stayed locked after the run)
        self._quiet = [s for s in self._quiet if len(s) < 5 or now - s[4] <= QUIET_TTL_S]
        for s in self._quiet:
            if abs(s[0] - px) <= SPOT_PX and abs(s[1] - py) <= SPOT_PX:
                return s
        return None

    def _target_misses(self, key):
        now = self._clock()
        self._tmiss = {k: v for k, v in self._tmiss.items() if now - v[1] <= QUIET_TTL_S}
        return self._tmiss.get(key, (0, 0))[0]

    def _record_target(self, key, hit):
        if key is None:
            return
        if hit:
            self._tmiss.pop(key, None)
        else:
            self._tmiss[key] = (self._target_misses(key) + 1, self._clock())

    def _record(self, px, py, hit):
        """Spots are [x, y, misses, [missed points]]. A hit clears the spot."""
        s = self._spot(px, py)
        if hit:
            if s is not None:
                self._quiet.remove(s)
            return 0
        if s is None:
            s = [px, py, 0, []]
            self._quiet.append(s)
        s[2] += 1
        s[3].append((px, py))
        if len(s) < 5:
            s.append(self._clock())
        else:
            s[4] = self._clock()
        return s[2]
