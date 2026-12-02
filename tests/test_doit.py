import unittest

from aimlayer.cleanup import plan_cleanup
from aimlayer.doit import DoError, DoRoute


def st(front_app="calc", extra=()):
    wins = [["calc", 10, "frame", "Calculator"], ["chrome", 20, "frame", "News"]] + list(extra)
    return {"time": 0, "apps": [["calc", 10], ["chrome", 20]], "windows": wins,
            "front": [front_app, 10 if front_app == "calc" else 20, "x"], "popups": {}, "tabs": {}}


class FakeA11y:
    def __init__(self, replies, checks=()):
        self.replies, self.checks, self.calls, self.checked = list(replies), list(checks), [], []

    def act(self, req):
        self.calls.append(req)
        return self.replies.pop(0)

    def check_expect(self, expect, app=None, timeout=3.0):
        self.checked.append(expect)
        return self.checks.pop(0)


class FakeZoom:
    def __init__(self, marks, click=None):
        self.marks, self.click, self.zooms, self.clicks = marks, click, [], []

    def zoom(self, req):
        self.zooms.append(req)
        # 0.5 shot -> physical 2x; region placed so (x*2-100, y*2-100) is the aim inside the zoom
        return {"zoom": "z1", "region": {"x": 100, "y": 100, "w": 320, "h": 220},
                "physical_width": 2560, "physical_height": 1440, "marks": self.marks, "png_base64": "P"}

    def click_in_zoom(self, req, confirmed=False):
        self.confirmed = confirmed
        self.clicks.append(req)
        return self.click or {"acted": True, "clicked": [260, 210], "changed": True}


class Rig:
    def __init__(self, a11y, zoom=None, states=None, focus_ok=True):
        self.states = list(states or [st()])
        self.logged, self.cleaned, self.focused = [], [], []
        self.r = DoRoute(a11y, zoom or FakeZoom([]), self.snap, plan_cleanup, self.run_cleanup,
                         lambda before, req: {}, self.focus, log=self.logged.append, clock=lambda: 0.0)
        self.focus_ok = focus_ok

    def snap(self):
        return self.states[0] if len(self.states) == 1 else self.states.pop(0)

    def run_cleanup(self, steps, ops, snap, before, app):
        self.cleaned.append([s["op"] for s in steps])
        return {"cleanup": "done", "steps": [], "incomplete": [], "left": []}

    def focus(self, app, search):
        self.focused.append(app)
        return self.focus_ok, "focused" if self.focus_ok else "not_focused"


PRESS = {"app": "calc", "name": "7", "action": "press", "expect": {"role": "text", "text": "7"}}
NEAR = {"x": 80, "y": 105, "shot_width": 1280, "shot_height": 720}     # physical (160,210) -> zoom (60,110)
MARK1 = {"n": 1, "cx": 60, "cy": 110, "w": 20, "h": 20}


class TestDo(unittest.TestCase):
    def test_atspi_verified(self):
        rig = Rig(FakeA11y([{"acted": True, "action": "click", "verified": "atspi_state", "element": "e1"}]))
        r = rig.r.do(dict(PRESS))
        self.assertEqual((r["result"], r["route"], r["verified"], r["attempts_used"]), ("done", "atspi", "atspi_state", 1))

    def test_focus_key_route_named(self):
        rig = Rig(FakeA11y([{"acted": True, "action": "focus+enter", "verified": "atspi_state"}]))
        self.assertEqual(rig.r.do(dict(PRESS))["route"], "focus_key")

    def test_fallback_goes_to_screenshot_and_clicks_mark1(self):
        a = FakeA11y([{"acted": False, "reason": "no_press_action"}], checks=[(True, {"x": 1})])
        z = FakeZoom([MARK1])
        rig = Rig(a, z)
        r = rig.r.do(dict(PRESS, near=NEAR))
        self.assertEqual((r["result"], r["route"], r["verified"]), ("done", "screenshot", "atspi_state"))
        self.assertEqual(z.clicks, [{"zoom": "z1", "mark": 1, "button": "left", "app": "calc", "target": "7"}])
        self.assertFalse(z.confirmed)              # previews are not skipped (Codex review 2026-11-27)
        self.assertEqual([t["route"] for t in r["routes_tried"]], ["atspi", "screenshot"])

    def test_point_outside_mark1_returns_choice(self):
        a = FakeA11y([{"acted": False, "reason": "not_found"}])
        z = FakeZoom([{"n": 1, "cx": 200, "cy": 110, "w": 20, "h": 20}])
        r = Rig(a, z).r.do(dict(PRESS, near=NEAR))
        self.assertEqual(r["result"], "needs_choice")
        self.assertEqual(z.clicks, [])
        self.assertEqual(r["attempts_used"], 0)

    def test_stop_reasons_do_not_fall_through(self):
        for reason in ("ambiguous", "not_enabled", "field_not_empty"):
            z = FakeZoom([MARK1])
            r = Rig(FakeA11y([{"acted": False, "reason": reason, "candidates": ["a", "b"]}]), z).r.do(dict(PRESS, near=NEAR))
            self.assertEqual((r["result"], r["reason"]), ("stopped", reason))
            self.assertEqual(z.zooms, [])

    def test_changed_but_not_met_stops_and_cleans(self):
        a = FakeA11y([{"acted": True, "action": "click", "verified": "none", "expect_met": False,
                       "diff": {"added": ["menu"], "removed": [], "window_changed": False}}])
        z = FakeZoom([MARK1])
        dialog = ["calc", 10, "dialog", "Oops"]
        rig = Rig(a, z, states=[st(), st(), st(extra=[dialog])])
        r = rig.r.do(dict(PRESS, near=NEAR))
        self.assertEqual((r["result"], r["reason"]), ("stopped", "changed_not_verified"))
        self.assertEqual(z.zooms, [])
        self.assertEqual(rig.cleaned, [["close_new_window", "refocus"]])
        self.assertEqual(len(rig.logged), 1)

    def test_no_change_falls_through_and_counts_two_attempts(self):
        a = FakeA11y([{"acted": True, "action": "click", "verified": "none", "expect_met": False,
                       "diff": {"added": [], "removed": [], "window_changed": False}}], checks=[(False, {})])
        z = FakeZoom([MARK1], click={"acted": True, "clicked": [160, 210], "changed": False})
        rig = Rig(a, z)
        r = rig.r.do(dict(PRESS, near=NEAR))
        self.assertEqual((r["result"], r["attempts_used"]), ("missed", 2))
        r2 = rig.r.do(dict(PRESS, near=NEAR))
        self.assertEqual((r2["result"], r2["reason"]), ("refused", "two_attempts_used"))
        self.assertEqual(len(a.calls), 1)

    def test_no_near_then_near_does_not_press_again(self):
        a = FakeA11y([{"acted": True, "action": "click", "verified": "none", "expect_met": False,
                       "diff": {"added": [], "removed": [], "window_changed": False}}], checks=[(True, {})])
        z = FakeZoom([MARK1])
        rig = Rig(a, z)
        self.assertEqual(rig.r.do(dict(PRESS))["result"], "needs_near")
        r = rig.r.do(dict(PRESS, near=NEAR))
        self.assertEqual(r["result"], "done")
        self.assertEqual(len(a.calls), 1)            # the element was pressed once, not twice
        self.assertEqual(r["attempts_used"], 2)

    def test_refocus_first_when_target_not_front(self):
        a = FakeA11y([{"acted": True, "action": "click", "verified": "atspi_state"}])
        rig = Rig(a, states=[st(front_app="chrome"), st()])
        r = rig.r.do(dict(PRESS, search="Calculator"))
        self.assertEqual(rig.focused, ["calc"])
        self.assertEqual(r["result"], "done")

    def test_not_front_without_search_stops_without_acting(self):
        a = FakeA11y([])
        r = Rig(a, states=[st(front_app="chrome")]).r.do(dict(PRESS))
        self.assertEqual((r["result"], r["reason"]), ("stopped", "target_not_front"))
        self.assertEqual(a.calls, [])

    def test_refocus_failure_stops(self):
        a = FakeA11y([])
        r = Rig(a, states=[st(front_app="chrome")], focus_ok=False).r.do(dict(PRESS, search="Calculator"))
        self.assertEqual(r["result"], "stopped")
        self.assertEqual(a.calls, [])

    def test_screenshot_miss_on_other_window_cleans_up(self):
        a = FakeA11y([{"acted": False, "reason": "not_found"}], checks=[(False, {})])
        z = FakeZoom([MARK1])
        rig = Rig(a, z, states=[st(), st(), st(front_app="chrome")])
        r = rig.r.do(dict(PRESS, near=NEAR))
        self.assertEqual(r["result"], "missed")
        self.assertEqual(rig.cleaned, [["refocus"]])

    def test_menu_uses_right_button_and_type_has_no_screenshot_route(self):
        a = FakeA11y([{"acted": False, "reason": "no_menu_action"}], checks=[(True, {})])
        z = FakeZoom([MARK1])
        Rig(a, z).r.do(dict(PRESS, action="menu", near=NEAR))
        self.assertEqual(z.clicks[0]["button"], "right")
        r = Rig(FakeA11y([{"acted": False, "reason": "not_found"}])).r.do(
            {"app": "calc", "name": "f", "action": "type", "text": "x", "near": NEAR})
        self.assertEqual((r["result"], r["reason"]), ("stopped", "no_route"))

    def test_no_expect_change_is_not_verified(self):
        a = FakeA11y([{"acted": True, "action": "click", "verified": "none", "changed": True,
                       "diff": {"added": ["x"], "removed": [], "window_changed": False}}])
        r = Rig(a).r.do({"app": "calc", "name": "7"})
        self.assertEqual((r["result"], r["verified"]), ("not_verified", "none"))

    def test_screenshot_click_without_expect_leaves_the_opened_menu(self):
        """Gate 3: do closed a menu Muse had opened on purpose (no expect given)."""
        menu = st()
        menu["popups"] = {"calc|10|Calculator": ["File menu"]}
        rig = Rig(FakeA11y([]), FakeZoom([MARK1]), states=[st(), st(), menu])
        r = rig.r.do({"app": "calc", "near": NEAR})
        self.assertEqual(r["result"], "not_verified")
        self.assertEqual(rig.cleaned, [])
        self.assertEqual(r["opened"][0]["undo"], "esc")            # how it would be closed ...
        self.assertTrue(r["opened"][0]["left_open"])                # ... but it was not

    def test_screenshot_click_with_unmet_expect_still_cleans_up(self):
        menu = st()
        menu["popups"] = {"calc|10|Calculator": ["File menu"]}
        rig = Rig(FakeA11y([], checks=[(False, {})]), FakeZoom([MARK1]), states=[st(), st(), menu])
        r = rig.r.do({"app": "calc", "near": NEAR, "expect": {"name": "Saved"}})
        self.assertEqual(r["result"], "missed")
        self.assertEqual(rig.cleaned[0][0], "esc")

    def test_point_only_targets_count_separately(self):
        r = Rig(FakeA11y([])).r
        k = r._key
        here = {"app": "calc", "near": NEAR}
        r._entry(k(here))                                       # the first attempt registers the spot
        self.assertEqual(k(here), k({"app": "calc", "near": dict(NEAR, x=NEAR["x"] + 5)}))   # same spot
        self.assertNotEqual(k(here), k({"app": "calc", "near": dict(NEAR, x=NEAR["x"] + 200)}))
        self.assertNotEqual(k(here), k({"app": "calc", "name": "7", "near": NEAR}))
        self.assertNotEqual(k(here), k({"app": "calc", "near": NEAR, "expect": {"name": "other"}}))

    def test_done_resets_the_attempt_count(self):
        ok = {"acted": True, "action": "click", "verified": "atspi_state"}
        rig = Rig(FakeA11y([ok, ok, ok]))
        for _ in range(3):
            self.assertEqual(rig.r.do(dict(PRESS))["result"], "done")

    def test_not_found_is_tried_again_on_the_next_call(self):
        """Dry run b: a not_found from an earlier run must not skip AT-SPI later."""
        a = FakeA11y([{"acted": False, "reason": "not_found"},
                      {"acted": True, "action": "click", "verified": "atspi_state"}])
        rig = Rig(a)
        self.assertEqual(rig.r.do(dict(PRESS))["result"], "needs_near")
        self.assertEqual(rig.r.do(dict(PRESS))["result"], "done")

    def test_bad_requests(self):
        rig = Rig(FakeA11y([]))
        for bad in ({}, {"app": "calc"}, {"app": "calc", "name": "7", "action": "drag"},
                    {"app": "calc", "name": "7", "near": {"x": 1}}):
            with self.assertRaises(DoError):
                rig.r.do(bad)


if __name__ == "__main__":
    unittest.main()


class DoPreviewTest(unittest.TestCase):
    """Codex review 2026-11-27: the do screenshot route skipped required previews."""

    def test_needs_confirm_from_the_zoom_route_is_handed_back(self):
        a = FakeA11y([{"acted": False, "reason": "no_press_action"}])
        z = FakeZoom([MARK1])
        z.click = {"op": "click_in_zoom", "acted": False, "result": "needs_confirm",
                   "reason": "small_target", "preview_png_base64": "x", "would_click": [1, 2]}
        rig = Rig(a, z)
        r = rig.r.do(dict(PRESS, near=dict(NEAR)))
        self.assertEqual(r["result"], "needs_confirm")
        self.assertEqual(r["reason"], "small_target")
        self.assertFalse(z.confirmed)
        self.assertEqual(r["attempts_used"], 0)


class DoRepeatTest(unittest.TestCase):
    """Cold start 2026-12-02: a key pressed with effect is not a failed attempt."""

    def test_same_key_with_effect_three_times_is_not_refused(self):
        r = {"acted": True, "action": "click", "verified": "none", "changed": True,
             "diff": {"added": ["x"]}}
        rig = Rig(FakeA11y([dict(r), dict(r), dict(r)]))
        press = {"app": "calc", "name": "=", "action": "press"}
        for _ in range(3):
            out = rig.r.do(dict(press))
            self.assertEqual(out["result"], "not_verified")
