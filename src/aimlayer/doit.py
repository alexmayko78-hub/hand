"""Gate 2: one "do" action. The controller names the app, the element, the action and what success
looks like; the layer picks the route, checks the result, and cleans up after its own mistakes.

Routes, in order (.kiro/specs/gate2-do-and-recover R1):
  1. AT-SPI action on the element;            reported as route "atspi"
  2. AT-SPI focus plus Enter/Space;            reported as route "focus_key" (a11y_act does 1 and 2)
  3. zoom at the controller's `near` point and click mark 1, only when `near` lies inside mark 1;
     otherwise the zoom and its marks go back to the controller to choose.  route "screenshot"
The next route is tried only when the previous one did nothing. A route that changed something
without meeting `expect` stops the action (after cleanup), so actions are never stacked.
At most two attempts per target (same app, element and action) within ATTEMPT_TTL_S.

Self-contained (stdlib + the sibling modules passed in) so the GUI helper can load it.
"""
from __future__ import annotations

import json
import time

ATTEMPT_TTL_S = 600
MAX_ATTEMPTS = 2
SPOT_SHARE = 0.01
# a11y fallbacks after which another route could still work
NEXT_ROUTE = ("not_found", "no_press_action", "no_menu_action", "cannot_focus", "stale_ref",
              "no_active_window")
# a11y fallbacks where another route would be guessing: stop and tell the controller
STOP = ("ambiguous", "not_enabled", "password_field", "field_not_empty", "not_editable", "text_field")
TARGET_KEYS = ("ref", "snapshot", "name", "name_contains", "role")


class DoError(Exception):
    """Bad request."""


def _aim_in_mark(mark, ax, ay):
    return (mark["cx"] - mark["w"] / 2.0 <= ax <= mark["cx"] + mark["w"] / 2.0 and
            mark["cy"] - mark["h"] / 2.0 <= ay <= mark["cy"] + mark["h"] / 2.0)


def _a11y_changed(r):
    d = r.get("diff") or {}
    return bool(r.get("changed") or d.get("added") or d.get("removed") or d.get("window_changed"))


class DoRoute:
    def __init__(self, a11y, zoom, snap, plan, run_cleanup, make_ops, focus, log=None,
                 clock=time.monotonic):
        """a11y: A11yRoute (act, check_expect); zoom: ZoomRoute (zoom, click_in_zoom);
        snap(): cleanup.snapshot_state; plan, run_cleanup: from cleanup; make_ops(before, req);
        focus(app, search) -> (ok, detail); log(entry): mistakes log."""
        self.a11y, self.zoom, self.snap = a11y, zoom, snap
        self.plan, self.run_cleanup, self.make_ops = plan, run_cleanup, make_ops
        self.focus, self.log, self.clock = focus, log or (lambda e: None), clock
        self._attempts = {}

    # ---- attempt accounting
    def _key(self, req):
        target = {k: req[k] for k in TARGET_KEYS if k in req and k != "snapshot"}
        near = req.get("near")
        if not target and isinstance(near, dict):
            # a point-only target is the spot itself: an earlier spot within SPOT_SHARE of the
            # shot size (about 25 px on this screen) is the same target
            fx, fy = near["x"] / float(near["shot_width"]), near["y"] / float(near["shot_height"])
            for k in self._attempts:
                p = json.loads(k)
                if p[:2] == [req["app"].lower(), req.get("action", "press")] and "spot" in p[2] and \
                        p[2].get("expect") == req.get("expect") and \
                        abs(p[2]["spot"][0] - fx) <= SPOT_SHARE and abs(p[2]["spot"][1] - fy) <= SPOT_SHARE:
                    return k
            # the expect is part of the target: another button at the same place is another target
            target = {"spot": [round(fx, 4), round(fy, 4)], "expect": req.get("expect")}
        return json.dumps([req["app"].lower(), req.get("action", "press"), target], sort_keys=True)

    def _entry(self, key):
        now = self.clock()
        self._attempts = {k: v for k, v in self._attempts.items() if now - v["t"] < ATTEMPT_TTL_S}
        return self._attempts.setdefault(key, {"n": 0, "t": now, "skip_a11y": False})

    def _used(self, key):
        return self._entry(key)["n"]

    def _count(self, key):
        e = self._entry(key)
        e["n"] += 1
        e["t"] = self.clock()

    # ---- main
    def do(self, req):
        if not isinstance(req, dict) or not isinstance(req.get("app"), str) or not req["app"]:
            raise DoError("do needs app")
        action = req.get("action", "press")
        if action not in ("press", "menu", "type"):
            raise DoError("action must be press|menu|type")
        if not any(req.get(k) is not None for k in ("ref", "name", "name_contains")) and not req.get("near"):
            raise DoError("give the element (ref, name or name_contains) and/or near")
        expect = req.get("expect")
        if expect is not None and not isinstance(expect, dict):
            raise DoError("expect must be an object")
        near = req.get("near")
        if near is not None and not all(type(near.get(k)) in (int, float)
                                        for k in ("x", "y", "shot_width", "shot_height")):
            raise DoError("near needs x, y, shot_width, shot_height")
        key = self._key(req)
        out = {"op": "do", "app": req["app"], "action": action, "routes_tried": [], "verified": "none",
               "cleanup": None}
        if self._used(key) >= MAX_ATTEMPTS:
            return self._end(out, key, "refused", reason="two_attempts_used",
                             detail="this target already had two attempts; report it as failed")

        # the target app must be in front before anything is done (a new window takes the focus)
        app = req["app"]
        front = self.snap()["front"]
        if not front or app.lower() not in front[0].lower():
            if not req.get("search"):
                return self._end(out, key, "stopped", reason="target_not_front",
                                 detail="front is %s; give search so the layer can bring %s back"
                                 % (front and front[0], app))
            ok, detail = self.focus(app, req["search"])
            out["refocused_first"] = {"ok": ok, "detail": detail}
            if not ok:
                return self._end(out, key, "stopped", reason="target_not_front", detail=detail)

        before = self.snap()
        if any(req.get(k) is not None for k in ("ref", "name", "name_contains")) and \
                not self._entry(key)["skip_a11y"]:
            r = self._route_a11y(req, action, expect, key, before, out)
            if r is not None:
                return r
        return self._route_screenshot(req, action, expect, key, before, out)

    def _route_a11y(self, req, action, expect, key, before, out):
        areq = {k: req[k] for k in TARGET_KEYS + ("text", "enter", "key", "replace", "timeout_ms",
                                                   "expect_after_enter") if k in req}
        areq.update(app=req["app"], action=action)
        if expect is not None:
            areq["expect"] = expect
        r = self.a11y.act(areq)
        if not r.get("acted"):
            reason = r.get("reason")
            out["routes_tried"].append({"route": "atspi", "outcome": "fallback", "reason": reason})
            if reason in NEXT_ROUTE:
                # nothing was done, so trying again later is harmless (the window may have changed);
                # only an element that was pressed with no effect is skipped from then on
                return None
            extra = {"candidates": r["candidates"]} if "candidates" in r else {}
            return self._end(out, key, "stopped", reason=reason, detail=r.get("detail"), **extra)
        self._count(key)
        route = "focus_key" if str(r.get("action", "")).startswith("focus+") else "atspi"
        out["route"], out["element"] = route, r.get("element")
        if r.get("verified") == "atspi_state":
            out["routes_tried"].append({"route": route, "outcome": "verified"})
            out.update(verified="atspi_state", observed=r.get("observed"))
            if "after_enter" in r:
                out["after_enter"] = r["after_enter"]
            return self._end(out, key, "done")
        after = self.snap()
        steps = self.plan(before, after, req["app"])
        changed = _a11y_changed(r) or bool(steps)
        out["routes_tried"].append({"route": route, "outcome": "changed_not_verified" if changed
                                    else "no_change", "observed": r.get("observed")})
        if expect is None and changed:
            out["diff"] = r.get("diff")
            # the press acted; pressing the same key again later ("=" twice) is a new press, not a
            # retry, so the attempt count starts over (cold start 2026-12-02: "=" reached 2 of 2)
            return self._end(out, key, "not_verified", acted=True,
                             detail="no expect given: something changed but nothing was checked")
        if changed:
            self._clean(out, steps, before, req, "a11y action changed something but expect is not met")
            return self._end(out, key, "stopped", reason="changed_not_verified",
                             detail="the element reacted but the expected result is not there; "
                                    "not trying another route on top of it")
        self._entry(key)["skip_a11y"] = True     # never press the same element again
        return None                     # nothing happened: the screenshot route may try

    def _route_screenshot(self, req, action, expect, key, before, out):
        if action == "type":
            return self._end(out, key, "stopped", reason="no_route",
                             detail="typing needs the AT-SPI route; the screenshot route only clicks")
        near = req.get("near")
        if near is None:
            return self._end(out, key, "needs_near",
                             detail="the AT-SPI routes did not work; call do again with near "
                                    "(a point on a screenshot you took and its size)")
        if self._used(key) >= MAX_ATTEMPTS:
            return self._end(out, key, "refused", reason="two_attempts_used")
        z = self.zoom.zoom({"x": near["x"], "y": near["y"], "shot_width": near["shot_width"],
                            "shot_height": near["shot_height"]})
        reg = z["region"]
        ax = near["x"] * z["physical_width"] / float(near["shot_width"]) - reg["x"]
        ay = near["y"] * z["physical_height"] / float(near["shot_height"]) - reg["y"]
        m1 = next((m for m in z.get("marks", []) if m["n"] == 1), None)
        if m1 is None or not _aim_in_mark(m1, ax, ay):
            out["routes_tried"].append({"route": "screenshot", "outcome": "needs_choice"})
            out.update(route="screenshot", zoom=z["zoom"], marks=z.get("marks", []),
                       png_base64=z.get("png_base64"), region=reg)
            return self._end(out, key, "needs_choice",
                             detail="your point is not inside mark 1; pick a mark with click_in_zoom "
                                    "(it counts toward the two attempts of this target)")
        # the controller's point lies inside mark 1. The usual preview rules still apply (small
        # target, look-alike rows, second attempt): being inside a mark is not a seen preview
        # (Codex review 2026-11-27)
        c = self.zoom.click_in_zoom({"zoom": z["zoom"], "mark": 1, "app": req["app"],
                                     "target": req.get("name") or req.get("name_contains"),
                                     "button": "right" if action == "menu" else "left"})
        out["route"] = "screenshot"
        if c.get("result") == "needs_confirm":
            out["routes_tried"].append({"route": "screenshot", "outcome": "needs_confirm", "reason": c.get("reason")})
            out.update(zoom=z["zoom"], preview_png_base64=c.get("preview_png_base64"),
                       closeup_png_base64=c.get("closeup_png_base64"), would_click=c.get("would_click"))
            return self._end(out, key, "needs_confirm", reason=c.get("reason"),
                             detail="look at the preview; if the cross is on the target send "
                                    "click_in_zoom {\"zoom\": \"%s\", \"confirm\": true} "
                                    "(it counts toward this target's two attempts)" % z["zoom"])
        if not c.get("acted"):
            out["routes_tried"].append({"route": "screenshot", "outcome": "refused", "reason": c.get("reason")})
            return self._end(out, key, "refused", reason=c.get("reason"), detail=c.get("detail"))
        self._count(key)
        out["clicked"] = c.get("clicked")
        if "after" in c:
            out["after"] = c["after"]
        met, seen = (self.a11y.check_expect(expect, req["app"]) if expect is not None else (None, None))
        after = self.snap()
        steps = self.plan(before, after, req["app"], expect_met=bool(met))
        if met:
            out["routes_tried"].append({"route": "screenshot", "outcome": "verified"})
            out.update(verified="atspi_state", observed=seen)
            return self._end(out, key, "done")
        if steps and expect is None:
            # Without expect nobody can tell a mistake from the menu or dialog the controller
            # wanted, so nothing is closed (Gate 3: do closed menus Muse had opened on purpose).
            # The new things are listed so the controller can close them itself.
            # nothing was closed: the controller may have wanted it. "undo" only says how it would be
            # closed (cold start 2026-12-02: "esc" here was read as "the helper pressed Esc")
            out["opened"] = [dict({k: st[k] for k in ("app", "title", "why") if k in st},
                                  undo=st.get("op"), left_open=True) for st in steps]
            out["note"] = "the click opened something; it was left open on purpose (nothing was closed)"
        elif steps:
            self._clean(out, steps, before, req, "screenshot click did not meet expect")
        out["routes_tried"].append({"route": "screenshot", "outcome": "not_verified" if expect is None
                                    else "missed", "observed": seen, "changed": c.get("changed")})
        if expect is None:
            return self._end(out, key, "not_verified", acted=bool(c.get("changed")),
                             detail="no expect given: check the after image or observe")
        return self._end(out, key, "missed", detail="expect not met after the click")

    def _clean(self, out, steps, before, req, why):
        ops = self.make_ops(before, req)
        res = self.run_cleanup(steps, ops, self.snap, before, req["app"])
        out["cleanup"] = res
        self.log({"app": req["app"], "target": {k: req[k] for k in TARGET_KEYS if k in req},
                  "action": req.get("action", "press"), "why": why, "plan": [s["op"] for s in steps],
                  "cleanup": res["cleanup"], "steps": [(s["step"]["op"], s["ok"], s["detail"])
                                                       for s in res["steps"]], "left": res["left"]})

    def _end(self, out, key, result, acted=False, **extra):
        out["result"] = result
        out.update({k: v for k, v in extra.items() if v is not None})
        out["attempts_used"] = self._used(key)
        if result == "done" or acted:
            # the target was reached: a later do on the same element is a new task
            self._attempts.pop(key, None)
        out.setdefault("route", "none")
        return out
