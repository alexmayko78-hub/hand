import base64
import io
import unittest

from PIL import Image, ImageDraw

from aimlayer.zoom import ZoomError, ZoomRoute, clamp_region, pixel_change


def png(color="white", box=None, size=(2560, 1440)):
    im = Image.new("RGB", size, color)
    if box:
        ImageDraw.Draw(im).rectangle(box, fill="red")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def cz(route, req):
    """click_in_zoom, confirming the preview when one is asked for (most fake images have no marks,
    so every point is 'not in a mark'). Tests of the preview itself call the route directly."""
    c = route.click_in_zoom(req)
    if c.get("result") == "needs_confirm":
        c = route.click_in_zoom({"zoom": req["zoom"], "confirm": True})
    return c


class Screen:
    """A fake screen: a button at (1400..1500, 800..860); clicking it shows a red dialog."""

    def __init__(self, reacts=True):
        self.reacts = reacts
        self.dialog = False
        self.clicks = []

    def capture(self):
        return png(box=(1300, 700, 1600, 900) if self.dialog else None)

    def click(self, x, y, button):
        self.clicks.append((x, y, button))
        if self.reacts and 1400 <= x < 1500 and 800 <= y < 860:
            self.dialog = True

    def signature(self):
        if self.dialog:
            return frozenset(["dialog Send", "app TelegramDesktop", "window Telegram"])
        return frozenset(["frame Telegram", "app TelegramDesktop", "window Telegram"])


class ZoomTest(unittest.TestCase):
    def route(self, screen, signature=True):
        self.t = 0.0
        return ZoomRoute(screen.capture, screen.click, screen.signature if signature else None,
                         clock=lambda: self.t, sleep=lambda s: None)

    def test_shot_point_is_scaled_from_the_given_image_size(self):
        s = Screen()
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(z["region"], {"x": 1290, "y": 720, "w": 320, "h": 220})   # centre 1450,830
        img = Image.open(io.BytesIO(base64.b64decode(z["png_base64"])))
        self.assertEqual(img.size, (320, 220))

    def test_click_converts_crop_point_and_reports_reaction(self):
        s = Screen()
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertEqual(s.clicks, [(1450, 830, "left")])
        self.assertTrue(c["changed"])
        self.assertEqual(c["change_seen_in"], ["atspi", "pixels"])
        self.assertEqual(c["verified"], "none")            # a reaction is not proof
        self.assertIn("dialog Send", c["tree_diff"]["added"])

    def test_one_click_per_zoom(self):
        s = Screen(reacts=False)
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        again = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertEqual((again["route"], again["reason"]), ("refused", "zoom_used"))
        self.assertEqual(len(s.clicks), 1)

    def test_run_g_pattern_is_stopped_after_two_clicks(self):
        """Five fresh zooms at the same place, same crop point, each click raising Chrome behind."""
        s = Screen(reacts=False)
        state = {"behind": False}
        def click(x, y, button):
            s.clicks.append((x, y, button))
            state["behind"] = True
        s.click = click
        tops = ["toplevel Google Chrome|Muse", "toplevel TelegramDesktop|Telegram"]
        s.signature = lambda: frozenset(["app Google Chrome", "window Muse"] + tops) if state["behind"] \
            else frozenset(["app TelegramDesktop", "window Telegram"] + tops)
        r = self.route(s)
        results = []
        for _ in range(5):
            state["behind"] = False                       # Muse switches back to Telegram
            z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
            results.append(cz(r, {"zoom": z["zoom"], "x": 160, "y": 110}))
        self.assertTrue(results[0]["changed"] and results[0]["counted_as_miss"])
        self.assertEqual(results[1]["reason"], "same_point_after_miss")
        self.assertEqual(len(s.clicks), 1)                 # was 5 in run G

    def test_with_pointer_resync_one_same_point_retry_is_allowed(self):
        s = Screen(reacts=False)
        self.t = 0.0
        r = ZoomRoute(s.capture, s.click, s.signature, clock=lambda: self.t, sleep=lambda x: None,
                      resyncs=True)
        for _ in range(2):
            z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
            self.assertTrue(cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})["acted"])
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})["route"], "refused")
        self.assertEqual(len(s.clicks), 2)

    def test_small_target_colour_change_counts_as_reaction(self):
        s = Screen(reacts=False)
        state = {"green": False}
        def click(x, y, button):
            s.clicks.append((x, y, button)); state["green"] = True
        s.click = click
        def cap():
            im = Image.new("RGB", (2560, 1440), "grey")
            ImageDraw.Draw(im).rectangle((1444, 824, 1455, 835), fill="green" if state["green"] else "red")
            b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()
        s.capture = cap
        r = self.route(s, signature=False)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertLess(c["pixels_changed"], 0.004)          # whole zoom: too small to see
        self.assertTrue(c["changed"])                        # the patch near the click sees it

    def test_second_try_must_be_a_new_point(self):
        s = Screen(reacts=False)
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(cz(r, {"zoom": z["zoom"], "x": 161, "y": 111})["reason"],
                         "same_point_after_miss")
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertTrue(cz(r, {"zoom": z["zoom"], "x": 168, "y": 104})["acted"])
        self.assertEqual(len(s.clicks), 2)

    def test_third_quiet_click_at_same_spot_is_refused_and_reaction_resets(self):
        s = Screen(reacts=False)
        r = self.route(s)
        for i in range(2):
            z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
            c = cz(r, {"zoom": z["zoom"], "x": 160 + i * 6, "y": 110})
            self.assertFalse(c["changed"])
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        third = cz(r, {"zoom": z["zoom"], "x": 168, "y": 112})
        self.assertEqual(third["reason"], "two_quiet_clicks_here")
        self.assertEqual(len(s.clicks), 2)
        far = cz(r, {"zoom": z["zoom"], "x": 20, "y": 20})       # another spot is fine
        self.assertTrue(far["acted"])
        s.reacts = True
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})["reason"],
                         "two_quiet_clicks_here")              # still refused: no reaction proven there

    def test_reaction_clears_the_spot(self):
        s = Screen(reacts=False)
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        s.reacts = True
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 166, "y": 108})        # re-measured point
        self.assertTrue(c["changed"])
        self.assertEqual(c["quiet_clicks_here"], 0)

    def test_stale_unknown_and_outside(self):
        s = Screen()
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(cz(r, {"zoom": z["zoom"], "x": 400, "y": 10})["reason"], "outside_zoom")
        self.assertEqual(cz(r, {"zoom": "z99", "x": 1, "y": 1})["reason"], "unknown_zoom")
        self.t = 1000.0
        self.assertEqual(cz(r, {"zoom": z["zoom"], "x": 1, "y": 1})["reason"], "zoom_stale")
        self.assertEqual(s.clicks, [])

    def test_pixels_alone_detect_change_without_tree(self):
        s = Screen()
        r = self.route(s, signature=False)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertEqual(c["change_seen_in"], ["pixels"])

    def test_change_outside_the_zoom_is_seen_on_the_whole_screen(self):
        s = Screen()
        s.capture_dialog_box = (100, 100, 900, 500)          # dialog appears far from the button
        s.capture = lambda: png(box=(100, 100, 900, 500) if s.dialog else None)
        r = self.route(s, signature=False)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertEqual(c["change_seen_in"], ["screen"])
        self.assertTrue(c["changed"])

    def test_clock_in_top_bar_is_not_a_change(self):
        s = Screen(reacts=False)
        tick = {"n": 0}
        def capture():
            tick["n"] += 1
            return png(box=(1200, 0, 1300 + tick["n"] * 10, 30))     # only the top bar changes
        s.capture = capture
        r = self.route(s, signature=False)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertFalse(cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})["changed"])

    def test_click_that_raises_another_app_is_flagged(self):
        s = Screen(reacts=False)
        state = {"behind": False}
        def click(x, y, button):
            s.clicks.append((x, y, button))
            state["behind"] = True                   # the click landed on Chrome behind Telegram
        s.click = click
        tops = ["toplevel Google Chrome|Muse", "toplevel TelegramDesktop|Telegram"]
        s.signature = lambda: frozenset(["app Google Chrome", "window Muse"] + tops) if state["behind"] \
            else frozenset(["app TelegramDesktop", "window Telegram"] + tops)
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertTrue(c["changed"])
        self.assertTrue(c["focus_moved_to_other_app"])
        self.assertTrue(c["counted_as_miss"])
        self.assertIn("Google Chrome", c["warning"])
        self.assertEqual(c["window_before"], {"app": "TelegramDesktop", "title": "Telegram"})

    def test_marks_find_the_button_and_a_mark_click_hits_its_centre(self):
        s = Screen()
        s.capture = lambda: png(box=(1300, 700, 1600, 900) if s.dialog else (1440, 820, 1455, 835))
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertTrue(z["marks"])
        m = z["marks"][0]                                   # nearest to the asked point
        self.assertTrue(16 <= m["w"] <= 18 and 16 <= m["h"] <= 18)       # edge filter may add 1 px a side
        c = cz(r, {"zoom": z["zoom"], "mark": m["n"]})
        self.assertEqual(s.clicks, [(1290 + m["cx"], 720 + m["cy"], "left")])
        self.assertTrue(1440 <= s.clicks[0][0] <= 1455 and 820 <= s.clicks[0][1] <= 835)
        self.assertEqual(c["mark"], m["n"])

    def test_unknown_mark_and_marks_off(self):
        s = Screen()
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720, "marks": False})
        self.assertEqual(z["marks"], [])
        self.assertEqual(cz(r, {"zoom": z["zoom"], "mark": 1})["reason"], "unknown_mark")
        self.assertEqual(s.clicks, [])

    def test_new_dialog_of_another_app_is_a_reaction_not_a_miss(self):
        s = Screen(reacts=False)
        state = {"open": False}
        def click(x, y, button):
            s.clicks.append((x, y, button))
            state["open"] = True                     # Telegram's paperclip opens Nautilus's chooser
        s.click = click
        def sig():
            if state["open"]:
                return frozenset(["app org.gnome.Nautilus", "window Choose Files",
                                  "toplevel TelegramDesktop|Telegram", "toplevel org.gnome.Nautilus|Choose Files"])
            return frozenset(["app TelegramDesktop", "window Telegram", "toplevel TelegramDesktop|Telegram"])
        s.signature = sig
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertTrue(c["focus_moved_to_other_app"])
        self.assertTrue(c["new_window"])
        self.assertFalse(c["counted_as_miss"])
        self.assertNotIn("warning", c)
        self.assertNotIn("toplevel", " ".join(c["tree_diff"]["added"]))

    def test_bad_requests(self):
        r = self.route(Screen())
        for bad in ({"x": 1, "y": 1}, {"x": 1, "y": 1, "shot_width": 0, "shot_height": 720},
                    {"x": 1, "y": 1, "shot_width": 1280, "shot_height": 720, "w": 5000}):
            with self.assertRaises(ZoomError):
                r.zoom(bad)
        with self.assertRaises(ZoomError):
            cz(r, {"zoom": "z1", "x": 1, "y": 1, "button": "middle"})
        with self.assertRaises(ZoomError):
            cz(r, {"zoom": "z1", "mark": "3"})

    def test_helpers(self):
        self.assertEqual(clamp_region(10, 10, 320, 220, 2560, 1440), (0, 0, 320, 220))
        self.assertEqual(clamp_region(2555, 1435, 320, 220, 2560, 1440), (2240, 1220, 320, 220))
        self.assertEqual(pixel_change(png(size=(50, 50)), png(size=(50, 50))), 0.0)
        self.assertGreater(pixel_change(png(size=(50, 50)), png(box=(0, 0, 9, 9), size=(50, 50))), 0.03)


if __name__ == "__main__":
    unittest.main()


class SlowReactionTest(unittest.TestCase):
    def test_a_slow_dialog_is_seen_and_not_counted_as_miss(self):
        """Upscayl, 2026-11-23: its file dialog appeared later than 0.5 s and was called a miss."""
        s = Screen()
        t = {"now": 0.0, "clicked_at": None}
        real_click = s.click

        def click(x, y, button):
            real_click(x, y, button)
            s.dialog, t["clicked_at"] = False, t["now"]     # the dialog is not there yet

        def capture():
            if t["clicked_at"] is not None and t["now"] - t["clicked_at"] >= 1.0:
                s.dialog = True                              # shows up after 1 s
            return Screen.capture(s)

        def sleep(sec):
            t["now"] += sec

        r = ZoomRoute(capture, click, None, clock=lambda: t["now"], sleep=sleep)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertTrue(c["changed"])
        self.assertFalse(c["counted_as_miss"])
        self.assertEqual(c["waited_s"], 1.0)

    def test_no_reaction_still_a_miss_after_waiting_three_seconds(self):
        s = Screen(reacts=False)
        slept = []
        r = ZoomRoute(s.capture, s.click, None, clock=lambda: 0.0, sleep=slept.append)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertTrue(c["counted_as_miss"])
        self.assertEqual((sum(slept), c["waited_s"]), (3.0, 3.0))


class SmallReactionTest(unittest.TestCase):
    """Gate 4, 2026-11-23: reactions too small for the old share thresholds."""

    def _route(self, capture, click, move=None, signature=None):
        return ZoomRoute(capture, click, signature, clock=lambda: 0.0, sleep=lambda s: None, move=move)

    def test_slider_handle_moving_two_pixels_is_a_reaction(self):
        st = {"x": 1440}
        def capture():
            return png(box=(st["x"], 820, st["x"] + 7, 840))       # an 8x21 handle
        def click(x, y, b):
            st["x"] += 2
        r = self._route(capture, click)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertTrue(c["changed"])
        self.assertFalse(c["counted_as_miss"])

    def test_hover_highlight_alone_is_not_a_reaction(self):
        st = {"hover": False}
        def capture():
            return png(box=(1400, 800, 1500, 860) if st["hover"] else None)
        def move(x, y):
            st["hover"] = True                                      # the button lights up on hover
        r = self._route(capture, lambda x, y, b: None, move=move)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertFalse(c["changed"])
        self.assertTrue(c["counted_as_miss"])

    def test_click_that_reaches_another_app_is_flagged_as_covered(self):
        s = Screen()
        def sig():
            return frozenset(["app org.gnome.Nautilus", "window inbox"] if s.clicks else
                             ["app org.gnome.Nautilus", "window inbox", "toplevel org.gnome.clocks|"])
        r = self._route(s.capture, s.click, signature=sig)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110, "app": "clocks"})
        self.assertTrue(c["counted_as_miss"])
        self.assertIn("covers the target", c["warning"])

    def test_zoom_at_the_screen_edge_says_where_the_point_is(self):
        s = Screen()
        r = self._route(s.capture, s.click)
        z = r.zoom({"x": 8, "y": 700, "shot_width": 1280, "shot_height": 720})
        self.assertTrue(z["shifted"])
        self.assertEqual(z["your_point"], [16, 1400 - z["region"]["y"]])
        z2 = r.zoom({"x": 640, "y": 360, "shot_width": 1280, "shot_height": 720})
        self.assertFalse(z2["shifted"])
        self.assertEqual(z2["your_point"], [160, 110])


class ConfirmTest(unittest.TestCase):
    """Preview before risky clicks (2026-11-23): small targets, points outside marks, second tries."""

    def setUp(self):
        self.s = Screen()
        self.r = ZoomRoute(self.s.capture, self.s.click, self.s.signature, clock=lambda: 0.0,
                           sleep=lambda x: None)

    def _small_target_zoom(self):
        cap = lambda: png(box=(1445, 825, 1456, 836))          # a 12 px square at 1450,830
        self.r = ZoomRoute(cap, self.s.click, None, clock=lambda: 0.0, sleep=lambda x: None)
        return self.r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})

    def test_small_target_needs_a_preview_then_confirm_clicks_once(self):
        z = self._small_target_zoom()
        m = z["marks"][0]
        p = self.r.click_in_zoom({"zoom": z["zoom"], "mark": m["n"]})
        self.assertEqual((p["result"], p["reason"], p["acted"]), ("needs_confirm", "small_target", False))
        self.assertEqual(self.s.clicks, [])
        for k in ("preview_png_base64", "closeup_png_base64"):
            Image.open(io.BytesIO(base64.b64decode(p[k])))
        c = self.r.click_in_zoom({"zoom": z["zoom"], "confirm": True})
        self.assertTrue(c["acted"])
        self.assertTrue(c["confirmed"])
        self.assertEqual(c["mark"], m["n"])
        self.assertEqual(len(self.s.clicks), 1)
        again = self.r.click_in_zoom({"zoom": z["zoom"], "confirm": True})
        self.assertEqual(again["reason"], "nothing_to_confirm")

    def test_a_corrected_point_gets_a_new_preview(self):
        z = self._small_target_zoom()
        self.r.click_in_zoom({"zoom": z["zoom"], "x": 10, "y": 10})
        p2 = self.r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertEqual(p2["result"], "needs_confirm")
        c = self.r.click_in_zoom({"zoom": z["zoom"], "confirm": True})
        self.assertEqual(self.s.clicks[0][:2], (1450, 830))

    def test_big_target_inside_a_mark_clicks_directly(self):
        cap = lambda: png(box=(1400, 800, 1499, 859))
        r = ZoomRoute(cap, self.s.click, None, clock=lambda: 0.0, sleep=lambda x: None)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = r.click_in_zoom({"zoom": z["zoom"], "mark": z["marks"][0]["n"]})
        self.assertTrue(c["acted"])
        self.assertFalse(c["confirmed"])

    def test_point_outside_marks_and_second_attempt_need_a_preview(self):
        z = self.r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})   # no marks: white
        p = self.r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertEqual(p["reason"], "point_not_in_a_mark")

    def test_after_image_shows_a_red_cross_where_the_click_landed(self):
        z = self._small_target_zoom()
        self.r.click_in_zoom({"zoom": z["zoom"], "x": 100, "y": 60})
        c = self.r.click_in_zoom({"zoom": z["zoom"], "confirm": True})
        self.assertEqual(c["after"]["cross_at"], [100, 60])
        im = Image.open(io.BytesIO(base64.b64decode(c["after"]["png_base64"]))).convert("RGB")
        self.assertEqual(im.getpixel((105, 60)), (230, 0, 0))
        self.assertNotEqual(im.getpixel((100, 60)), (230, 0, 0))        # the point itself stays visible

    def test_second_attempt_at_a_missed_spot_needs_a_preview(self):
        cap = lambda: png(box=(1400, 800, 1499, 859))                  # big button, no reaction
        clicks = []
        r = ZoomRoute(cap, lambda x, y, b: clicks.append((x, y)), None, clock=lambda: 0.0, sleep=lambda x: None)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        first = r.click_in_zoom({"zoom": z["zoom"], "mark": z["marks"][0]["n"]})
        self.assertTrue(first["counted_as_miss"])
        z2 = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        p = r.click_in_zoom({"zoom": z2["zoom"], "x": 155, "y": 105})
        self.assertEqual(p["reason"], "second_attempt")
        self.assertEqual(len(clicks), 1)

    def test_target_size_is_reported_for_previews_and_clicks(self):
        z = self._small_target_zoom()
        m = z["marks"][0]
        p = self.r.click_in_zoom({"zoom": z["zoom"], "mark": m["n"]})
        self.assertEqual(p["target_box"], [m["w"], m["h"]])
        c = self.r.click_in_zoom({"zoom": z["zoom"], "confirm": True})
        self.assertEqual(c["target_box"], [m["w"], m["h"]])

    def test_a_mark_away_from_the_zoom_aim_needs_a_preview(self):
        cap = lambda: png(box=(1400, 800, 1499, 859))            # big button left of the aim
        r = ZoomRoute(cap, self.s.click, None, clock=lambda: 0.0, sleep=lambda x: None)
        z = r.zoom({"x": 775, "y": 470, "shot_width": 1280, "shot_height": 720})   # aim far below it
        p = r.click_in_zoom({"zoom": z["zoom"], "mark": z["marks"][0]["n"]})
        self.assertEqual(p["reason"], "mark_away_from_your_point")
        z2 = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})  # aim on it
        c = r.click_in_zoom({"zoom": z2["zoom"], "mark": z2["marks"][0]["n"]})
        self.assertTrue(c["acted"])


class ShellClickTest(unittest.TestCase):
    """Gate 6: a Dock click that brings another app's open window to the front is the intended
    reaction, not a click behind the target."""

    def _route(self, front_after):
        state = {"clicked": False}
        def sig():
            app = front_after if state["clicked"] else "yelp"
            return frozenset(["app %s" % app, "window w", "toplevel yelp|w", "toplevel papers|w"])
        def click(x, y, b):
            state["clicked"] = True
        cap = lambda: png(box=(10, 700, 60, 750) if state["clicked"] else None)
        return ZoomRoute(cap, click, sig, clock=lambda: 0.0, sleep=lambda x: None)

    def test_dock_click_raising_another_app_is_a_hit(self):
        r = self._route("papers")
        z = r.zoom({"x": 16, "y": 362, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": z["your_point"][0], "y": z["your_point"][1]})
        self.assertFalse(c["counted_as_miss"])
        self.assertNotIn("warning", c)

    def test_window_click_raising_another_app_is_still_a_miss(self):
        r = self._route("papers")
        z = r.zoom({"x": 640, "y": 360, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertTrue(c["counted_as_miss"])

    def test_naming_the_app_that_came_forward_makes_it_a_hit(self):
        r = self._route("papers")
        z = r.zoom({"x": 640, "y": 360, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "x": 160, "y": 110, "app": "papers"})
        self.assertFalse(c["counted_as_miss"])

    def test_a_locked_spot_is_forgotten_after_ten_minutes(self):
        s = Screen(reacts=False)
        t = {"now": 0.0}
        r = ZoomRoute(s.capture, s.click, None, clock=lambda: t["now"], sleep=lambda x: None)
        for dx in (0, 6):
            z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
            cz(r, {"zoom": z["zoom"], "x": 160 + dx, "y": 110})
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(cz(r, {"zoom": z["zoom"], "x": 163, "y": 110})["reason"], "two_quiet_clicks_here")
        t["now"] = 601.0
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertTrue(cz(r, {"zoom": z["zoom"], "x": 163, "y": 110})["acted"])


def rows_png(rows, size=(2560, 1440)):
    """Grey text-like bars: rows is a list of (x, y, w, h) boxes in physical pixels."""
    im = Image.new("RGB", size, (60, 60, 60))
    d = ImageDraw.Draw(im)
    for x, y, w, h in rows:
        d.rectangle((x, y, x + w - 1, y + h - 1), fill=(230, 230, 230))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class V19Test(unittest.TestCase):
    """v19: fewer and smaller images per click, previews for look-alike rows, pointer parked,
    optional screenshot with the click answer."""

    def _route(self, cap, **kw):
        self.clicks = []
        return ZoomRoute(cap, lambda x, y, b: self.clicks.append((x, y)), None, clock=lambda: 0.0,
                         sleep=lambda x: None, **kw)

    def test_clean_image_only_when_asked(self):
        r = self._route(lambda: png(box=(1400, 800, 1499, 859)))
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertTrue(z["marks"])
        self.assertNotIn("clean_png_base64", z)
        z2 = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720, "clean": True})
        self.assertIn("clean_png_base64", z2)

    def test_closeup_only_for_small_targets(self):
        r = self._route(lambda: png())
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        p = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertEqual(p["reason"], "point_not_in_a_mark")
        self.assertIn("preview_png_base64", p)
        self.assertNotIn("closeup_png_base64", p)

    def test_lookalike_menu_rows_need_a_preview(self):
        # three menu rows 14 px high, 36 px apart, left-aligned (GNOME's Suspend / Restart / Power Off)
        rows = [(1400, 790, 60, 14), (1400, 826, 70, 14), (1400, 862, 80, 14)]
        r = self._route(lambda: rows_png(rows))
        z = r.zoom({"x": 720, "y": 434, "shot_width": 1280, "shot_height": 720})   # aim on the last row
        m = [m for m in z["marks"] if m["cy"] + z["region"]["y"] > 862][0]
        p = r.click_in_zoom({"zoom": z["zoom"], "mark": m["n"]})
        self.assertEqual(p["reason"], "lookalike_neighbours")
        self.assertEqual(self.clicks, [])

    def test_a_lone_big_button_still_clicks_directly_and_preview_can_be_asked(self):
        r = self._route(lambda: png(box=(1400, 800, 1499, 859)))
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        p = r.click_in_zoom({"zoom": z["zoom"], "mark": z["marks"][0]["n"], "preview": True})
        self.assertEqual(p["reason"], "asked")
        c = r.click_in_zoom({"zoom": z["zoom"], "confirm": True})
        self.assertTrue(c["acted"])

    def test_aim_a_few_pixels_off_a_text_row_is_not_mark_away(self):
        r = self._route(lambda: rows_png([(1400, 830, 120, 12)]))
        z = r.zoom({"x": 730, "y": 409, "shot_width": 1280, "shot_height": 720})   # 12 px above the row
        c = r.click_in_zoom({"zoom": z["zoom"], "mark": z["marks"][0]["n"]})
        self.assertTrue(c["acted"])

    def test_pointer_is_parked_and_shot_comes_with_the_answer(self):
        state = {"on": False, "parked": 0}
        cap = lambda: png(box=(1300, 700, 1600, 900) if state["on"] else (1400, 800, 1499, 859))
        r = ZoomRoute(cap, lambda x, y, b: state.update(on=True), None, clock=lambda: 0.0,
                      sleep=lambda x: None, park=lambda: state.update(parked=state["parked"] + 1))
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = r.click_in_zoom({"zoom": z["zoom"], "mark": z["marks"][0]["n"], "shot": True})
        self.assertFalse(c["counted_as_miss"])
        self.assertEqual(state["parked"], 2)       # before the zoom picture (v24) and after the click
        r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(state["parked"], 2)       # still parked: no second move
        self.assertEqual((c["shot"]["width"], c["shot"]["height"]), (1280, 720))
        self.assertNotIn("png_base64", c["after"])          # the shot shows it; cross_at stays
        self.assertIn("cross_at", c["after"])

    def test_a_miss_keeps_the_after_image_even_with_a_shot(self):
        r = self._route(lambda: png(box=(1400, 800, 1499, 859)))
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = r.click_in_zoom({"zoom": z["zoom"], "mark": z["marks"][0]["n"], "shot": 0.25})
        self.assertTrue(c["counted_as_miss"])
        self.assertIn("png_base64", c["after"])
        self.assertEqual(c["shot"]["width"], 640)

    def test_shot_given_with_the_first_request_survives_the_preview(self):
        r = self._route(lambda: png())
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110, "shot": True})
        c = r.click_in_zoom({"zoom": z["zoom"], "confirm": True})
        self.assertIn("shot", c)

    def test_bad_shot_scale(self):
        r = self._route(lambda: png())
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        with self.assertRaises(ZoomError):
            r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110, "shot": 3})


class ReadbackTest(unittest.TestCase):
    def test_new_focused_control_is_reported_and_matched(self):
        from aimlayer.zoom import _readback
        b = frozenset(["app calc", "window Calculator", 'push button "7" actions=click',
                       'push button "8" actions=click'])
        a = frozenset(["app calc", "window Calculator", 'push button "7" actions=click',
                       'push button "8" actions=click [focused]'])
        rb = _readback(b, a, "8")
        self.assertEqual(rb["lines"], ['push button "8" actions=click [focused]'])
        self.assertTrue(rb["match"])
        self.assertIsNone(_readback(b, a, "7")["match"])
        self.assertIsNone(_readback(b, b, "7")["match"])         # nothing seen: unknown
        self.assertIsNone(_readback(None, a, "7"))
        # an unnamed text field that got focus says nothing about which key was pressed
        t = frozenset(["app calc", "window Calculator", 'text "" text="7" actions=menu [focused,editable]'])
        self.assertIsNone(_readback(b, t, "C")["match"])
        m = frozenset(["app p", "window w", 'menu item "Power Off\u2026" actions=click [focused]'])
        self.assertTrue(_readback(frozenset(["app p", "window w"]), m, "power off")["match"])

    def test_readback_and_target_reach_the_click_answer(self):
        state = {"on": False}
        sig = lambda: frozenset(["app a", "window w", 'toggle button "Bluetooth" [%s]' %
                                 ("checked" if state["on"] else "enabled")])
        cap = lambda: png(box=(1300, 700, 1600, 900) if state["on"] else (1400, 800, 1499, 859))
        r = ZoomRoute(cap, lambda x, y, b: state.update(on=True), sig, clock=lambda: 0.0,
                      sleep=lambda x: None)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = r.click_in_zoom({"zoom": z["zoom"], "mark": z["marks"][0]["n"], "target": "bluetooth",
                             "preview": True})
        c = r.click_in_zoom({"zoom": z["zoom"], "confirm": True})
        self.assertTrue(c["readback"]["match"])
        self.assertEqual(c["readback"]["target"], "bluetooth")


class ZoomClickTest(unittest.TestCase):
    def test_big_lone_target_is_clicked_in_one_call(self):
        s = Screen()
        r = ZoomRoute(s.capture, s.click, s.signature, clock=lambda: 0.0, sleep=lambda x: None)
        # the fake button at 1400..1500 x 800..860 is drawn only after the click, so draw it first
        cap = lambda: png(box=(1300, 700, 1600, 900) if s.dialog else (1400, 800, 1499, 859))
        r = ZoomRoute(cap, s.click, s.signature, clock=lambda: 0.0, sleep=lambda x: None)
        c = r.zoom_click({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720, "shot": True})
        self.assertEqual(c["op"], "zoom_click")
        self.assertTrue(c["acted"])
        self.assertFalse(c["counted_as_miss"])
        self.assertIn("png_base64", c["after"])            # kept: the caller never saw the zoom
        self.assertIn("shot", c)
        self.assertEqual(len(s.clicks), 1)
        self.assertTrue(1400 <= s.clicks[0][0] < 1500 and 800 <= s.clicks[0][1] < 860)

    def test_point_outside_every_mark_only_zooms(self):
        clicks = []
        r = ZoomRoute(lambda: png(), lambda x, y, b: clicks.append(1), None, clock=lambda: 0.0,
                      sleep=lambda x: None)
        z = r.zoom_click({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual((z["result"], z["acted"]), ("zoom_only", False))
        self.assertIn("png_base64", z)
        self.assertEqual(clicks, [])

    def test_small_target_gets_the_preview_and_confirm_finishes_it(self):
        clicks = []
        r = ZoomRoute(lambda: png(box=(1445, 825, 1456, 836)), lambda x, y, b: clicks.append((x, y)),
                      None, clock=lambda: 0.0, sleep=lambda x: None)
        p = r.zoom_click({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual((p["result"], p["reason"]), ("needs_confirm", "small_target"))
        self.assertEqual(clicks, [])
        c = r.click_in_zoom({"zoom": p["zoom"], "confirm": True})
        self.assertTrue(c["acted"])
        self.assertEqual(len(clicks), 1)


def keys_png(size=(2560, 1440)):
    """Two soft keys one above the other, 6 px apart: (1400..1463, 800..843) and (1400..1463, 850..893)."""
    im = Image.new("RGB", size, (36, 36, 36))
    d = ImageDraw.Draw(im)
    for y in (800, 850):
        d.rectangle((1400, y, 1463, y + 43), fill=(58, 58, 58))
        d.rectangle((1428, y + 18, 1435, y + 25), fill=(230, 230, 230))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class V24Test(unittest.TestCase):
    """v24 (2026-11-25, after Gate 7): snapping near points, parking before zoom, Shell menus."""

    def _route(self, clicks, **kw):
        return ZoomRoute(keys_png, lambda x, y, b: clicks.append((x, y)), kw.pop("signature", None),
                         clock=lambda: 0.0, sleep=lambda s: None, **kw)

    def _zoom(self, r):
        return r.zoom({"x": 716, "y": 423, "shot_width": 1280, "shot_height": 720})   # 1432, 846

    def test_point_measured_in_the_zoom_is_not_moved(self):
        """A controller's own x, y in click_in_zoom is clicked as measured, after a preview: moving
        it made a small control next to a box unreachable (review 2026-11-26)."""
        clicks = []
        r = self._route(clicks)
        z = self._zoom(r)
        x0, y0 = z["region"]["x"], z["region"]["y"]
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 1468 - x0, "y": 820 - y0})   # 4 px right of key 1
        self.assertEqual(c["reason"], "point_not_in_a_mark")
        self.assertEqual(c["would_click"], [1468, 820])
        r.click_in_zoom({"zoom": z["zoom"], "confirm": True})
        self.assertEqual(clicks, [(1468, 820)])

    def test_zoom_click_point_just_off_one_key_is_moved_and_confirmed(self):
        clicks = []
        r = self._route(clicks)
        c = r.zoom_click({"x": 734, "y": 410, "shot_width": 1280, "shot_height": 720})   # 1468, 820
        self.assertEqual(c["reason"], "snapped_to_mark")
        r.click_in_zoom({"zoom": c["zoom"], "confirm": True})
        self.assertEqual(clicks, [(1432, 822)])

    def test_point_in_the_gap_between_two_keys_is_not_moved(self):
        clicks = []
        r = self._route(clicks)
        z = self._zoom(r)
        x0, y0 = z["region"]["x"], z["region"]["y"]
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 1430 - x0, "y": 846 - y0})   # mid gap
        self.assertEqual(c["reason"], "point_not_in_a_mark")
        self.assertEqual(len(c["snap"]["between_marks"]), 2)
        self.assertEqual(c["would_click"], [1430, 846])

    def test_zoom_click_near_a_key_previews_the_snapped_point(self):
        clicks = []
        r = self._route(clicks)
        c = r.zoom_click({"x": 734, "y": 410, "shot_width": 1280, "shot_height": 720})   # 1468, 820
        self.assertEqual(c["result"], "needs_confirm")
        self.assertEqual(c["reason"], "snapped_to_mark")
        self.assertEqual(c["would_click"], [1432, 822])
        self.assertEqual(clicks, [])

    def _menu_route(self, clicks, menu, close_ok=True, app="gnome-calculator"):
        closed = []
        def close():
            closed.append(1)
            if close_ok:
                menu["open"] = False
            return close_ok
        sig = lambda: frozenset(["app %s" % app, "window Calculator", "toplevel %s|Calculator" % app])
        r = self._route(clicks, signature=sig, shell_menu=lambda: menu["open"], close_shell_menu=close)
        return r, closed

    def test_open_shell_menu_is_closed_before_a_click_meant_for_an_app(self):
        clicks, menu = [], {"open": True}
        r, closed = self._menu_route(clicks, menu)
        z = self._zoom(r)
        c = cz(r, {"zoom": z["zoom"], "x": 32, "y": 22 - 46 + 110, "app": "calculator"})
        self.assertEqual(closed, [1])
        self.assertTrue(c["shell_menu"]["closed"])
        self.assertEqual(len(clicks), 1)

    def test_open_shell_menu_is_left_alone_without_an_app(self):
        clicks, menu = [], {"open": True}
        r, closed = self._menu_route(clicks, menu)
        z = self._zoom(r)
        c = cz(r, {"zoom": z["zoom"], "x": 32, "y": 86})
        self.assertEqual(closed, [])
        self.assertFalse(c["shell_menu"]["closed"])
        self.assertIn("menu was open", c["warning"])
        self.assertEqual(len(clicks), 1)

    def test_menu_that_does_not_close_refuses_the_click_and_keeps_the_zoom(self):
        clicks, menu = [], {"open": True}
        r, closed = self._menu_route(clicks, menu, close_ok=False)
        z = self._zoom(r)
        c = cz(r, {"zoom": z["zoom"], "x": 32, "y": 86, "app": "calculator"})
        self.assertEqual(c["reason"], "shell_menu_open")
        self.assertEqual(clicks, [])
        menu["open"] = False
        c = cz(r, {"zoom": z["zoom"], "x": 32, "y": 86, "app": "calculator"})
        self.assertTrue(c["acted"])

    def test_no_menu_no_change(self):
        clicks, menu = [], {"open": False}
        r, closed = self._menu_route(clicks, menu)
        z = self._zoom(r)
        c = cz(r, {"zoom": z["zoom"], "x": 32, "y": 86, "app": "calculator"})
        self.assertEqual(closed, [])
        self.assertNotIn("shell_menu", c)


class V24GapTest(unittest.TestCase):
    def test_zoom_click_in_a_gap_names_both_marks_and_clicks_nothing(self):
        clicks = []
        r = ZoomRoute(keys_png, lambda x, y, b: clicks.append((x, y)), None, clock=lambda: 0.0,
                      sleep=lambda s: None)
        c = r.zoom_click({"x": 715, "y": 423, "shot_width": 1280, "shot_height": 720})   # 1430, 846
        self.assertEqual(c["result"], "zoom_only")
        self.assertEqual(len(c["snap"]["between_marks"]), 2)
        self.assertEqual(clicks, [])


class KeypadScreen:
    """Four soft keys in a row (1400..1463, 1480.., 1560.., 1640.. x 800..843). A click on a key
    lights a display square above it; a click on key 4 can be set to do nothing."""

    def __init__(self, dead=()):
        self.lit, self.clicks, self.dead = set(), [], set(dead)

    def capture(self):
        im = Image.new("RGB", (2560, 1440), (36, 36, 36))
        d = ImageDraw.Draw(im)
        for k, x in enumerate((1400, 1480, 1560, 1640)):
            d.rectangle((x, 800, x + 63, 843), fill=(58, 58, 58))
            d.rectangle((x + 28, 818, x + 35, 825), fill=(230, 230, 230))
            if k in self.lit:
                d.rectangle((x + 20, 760, x + 43, 783), fill=(230, 230, 230))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()

    def click(self, x, y, b):
        self.clicks.append((x, y))
        for k, kx in enumerate((1400, 1480, 1560, 1640)):
            if kx <= x <= kx + 63 and 800 <= y <= 843 and k not in self.dead:
                self.lit.add(k)


class SeriesTest(unittest.TestCase):
    """click_series (v26): several clicks from one screenshot, stopping at the first doubt."""

    def _route(self, screen):
        return ZoomRoute(screen.capture, screen.click, None, clock=lambda: 0.0, sleep=lambda s: None)

    def _steps(self, keys):
        return [{"x": (1432 + 80 * k) / 2.0, "y": 822 / 2.0, "target": "key %d" % k} for k in keys]

    def test_all_steps_clicked_in_order_and_one_shot_at_the_end(self):
        s = KeypadScreen()
        r = self._route(s)
        out = r.click_series({"steps": self._steps([0, 1, 2]), "shot_width": 1280, "shot_height": 720,
                              "shot": True})
        self.assertEqual(out["steps_done"], 3)
        self.assertIsNone(out["stop_reason"])
        self.assertEqual([c[0] for c in s.clicks], [1432, 1512, 1592])
        self.assertIn("shot_id", out["shot"])
        self.assertFalse(any("after" in st for st in out["steps"]))     # no per-step images on hits

    def test_stops_at_a_click_with_no_reaction_and_skips_the_rest(self):
        s = KeypadScreen(dead={1})
        r = self._route(s)
        out = r.click_series({"steps": self._steps([0, 1, 2, 3]), "shot_width": 1280, "shot_height": 720})
        self.assertEqual(out["stop_reason"], "miss")
        self.assertEqual(out["stopped_at"], 2)
        self.assertEqual(len(s.clicks), 2)
        self.assertIn("after", out["steps"][-1])

    def test_stops_before_a_point_that_needs_a_preview(self):
        s = KeypadScreen()
        r = self._route(s)
        steps = self._steps([0]) + [{"x": 1468 / 2.0, "y": 822 / 2.0, "target": "next to key 0"}] + self._steps([2])
        out = r.click_series({"steps": steps, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(out["steps_done"], 1)
        self.assertEqual(out["stop_reason"], "needs_confirm")
        self.assertIn("zoom", out["steps"][-1])
        self.assertEqual(len(s.clicks), 1)
        # the controller can finish that step on the returned zoom
        c = r.click_in_zoom({"zoom": out["steps"][-1]["zoom"], "confirm": True})
        self.assertTrue(c["acted"])

    def test_bad_requests(self):
        r = self._route(KeypadScreen())
        for req in ({"steps": [], "shot_width": 1280, "shot_height": 720},
                    {"steps": self._steps([0]) * 17, "shot_width": 1280, "shot_height": 720},
                    {"steps": self._steps([0])},
                    {"steps": [{"x": 1}], "shot_width": 1280, "shot_height": 720},
                    {"steps": self._steps([0]), "shot_width": 1280, "shot_height": 720, "shot": 5}):
            with self.assertRaises(ZoomError):
                r.click_series(req)


class SeriesReviewFixesTest(unittest.TestCase):
    """Review 2026-11-26: validation before any click, stop result, labels, Escape not claimed."""

    def _route(self, screen, **kw):
        return ZoomRoute(screen.capture, screen.click, kw.pop("signature", None), clock=lambda: 0.0,
                         sleep=lambda s: None, **kw)

    def test_a_bad_later_step_is_refused_before_any_click(self):
        s = KeypadScreen()
        r = self._route(s)
        steps = [{"x": 716, "y": 411}, {"x": 756, "y": 411, "button": "middle"}]
        with self.assertRaises(ZoomError):
            r.click_series({"steps": steps, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(s.clicks, [])

    def test_stop_sets_result_so_the_rest_of_the_batch_is_not_run(self):
        s = KeypadScreen(dead={1})
        out = self._route(s).click_series({"steps": [{"x": 716, "y": 411}, {"x": 756, "y": 411}, {"x": 796, "y": 411}],
                                           "shot_width": 1280, "shot_height": 720})
        self.assertEqual(out["result"], "stopped")
        self.assertEqual(out["steps"][-1]["result"], "missed")
        self.assertEqual((out["steps_done"], out["clicks_made"]), (1, 2))
        self.assertEqual(len(out["_details"]), 2)

    def test_menu_not_closed_by_the_helper_is_a_warning_not_a_claim(self):
        s = KeypadScreen()
        sig = lambda: frozenset(["app gnome-calculator", "window C", "toplevel gnome-calculator|C"])
        r = self._route(s, signature=sig, shell_menu=lambda: True, close_shell_menu=lambda: None)
        z = r.zoom({"x": 716, "y": 411, "shot_width": 1280, "shot_height": 720})
        c = r.click_in_zoom({"zoom": z["zoom"], "mark": z["marks"][0]["n"], "app": "calculator"})
        if c.get("result") == "needs_confirm":
            c = r.click_in_zoom({"zoom": z["zoom"], "confirm": True})
        self.assertFalse(c["shell_menu"]["closed"])
        self.assertIn("menu was open", c["warning"])

    def test_note_act_unparks_the_pointer(self):
        parks = []
        r = self._route(KeypadScreen(), park=lambda: parks.append(1))
        r.zoom({"x": 716, "y": 411, "shot_width": 1280, "shot_height": 720})
        r.zoom({"x": 716, "y": 411, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(len(parks), 1)
        r.note_act()                          # e.g. a raw click elsewhere moved the pointer
        r.zoom({"x": 716, "y": 411, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(len(parks), 2)


class TargetMissCapTest(unittest.TestCase):
    """v28: two misses on one named target stop a third click, even 15+ px away (owner 2026-11-27)."""

    def _route(self, screen):
        return ZoomRoute(screen.capture, screen.click, None, clock=lambda: 0.0, sleep=lambda s: None)

    def _try(self, r, x, target):
        z = r.zoom({"x": x / 2.0, "y": 411, "shot_width": 1280, "shot_height": 720})
        return cz(r, {"zoom": z["zoom"], "x": 160, "y": 110, "app": "calculator", "target": target})

    def test_third_click_on_the_same_target_is_refused_at_a_new_spot(self):
        s = KeypadScreen(dead={0, 1, 2, 3})
        r = self._route(s)
        self.assertTrue(self._try(r, 1432, "equals")["counted_as_miss"])
        self.assertTrue(self._try(r, 1512, "equals")["counted_as_miss"])
        c = self._try(r, 1592, "equals")                    # 80 px away: a new spot
        self.assertEqual(c["reason"], "two_misses_on_target")
        self.assertEqual(len(s.clicks), 2)

    def test_other_targets_and_unnamed_clicks_are_not_blocked(self):
        s = KeypadScreen(dead={0, 1, 2, 3})
        r = self._route(s)
        self._try(r, 1432, "equals")
        self._try(r, 1512, "Equals ")                       # same target, other spelling
        self.assertTrue(self._try(r, 1592, "plus")["acted"])
        self.assertTrue(self._try(r, 1672, None)["acted"])

    def test_a_hit_clears_the_count(self):
        s = KeypadScreen(dead={0})
        r = self._route(s)
        self._try(r, 1432, "seven")
        self.assertFalse(self._try(r, 1512, "seven")["counted_as_miss"])
        s.dead = {0, 1, 2, 3}
        self._try(r, 1592, "seven")
        self.assertTrue(self._try(r, 1672, "seven")["acted"])


class CodexReviewFixesTest(unittest.TestCase):
    """Codex review 2026-11-27."""

    def test_a_click_whose_check_fails_is_still_reported_as_made(self):
        s = KeypadScreen()
        calls = {"n": 0}
        def capture():
            calls["n"] += 1
            if s.clicks:                       # every capture after the click fails
                raise RuntimeError("portal gone")
            return s.capture()
        r = ZoomRoute(capture, s.click, None, clock=lambda: 0.0, sleep=lambda x: None)
        z = r.zoom({"x": 716, "y": 411, "shot_width": 1280, "shot_height": 720})
        c = cz(r, {"zoom": z["zoom"], "mark": z["marks"][0]["n"], "target": "k0"})
        self.assertTrue(c["acted"])
        self.assertTrue(c["counted_as_miss"])
        self.assertIn("check_failed", c)
        self.assertEqual(len(s.clicks), 1)

    def test_retry_on_a_zoom_taken_before_the_miss_is_refused(self):
        t = [0.0]
        s = KeypadScreen(dead={0})
        r = ZoomRoute(s.capture, s.click, None, clock=lambda: t[0], sleep=lambda x: None)
        old = r.zoom({"x": 716, "y": 411, "shot_width": 1280, "shot_height": 720})["zoom"]
        first = r.zoom({"x": 716, "y": 411, "shot_width": 1280, "shot_height": 720})["zoom"]
        t[0] = 1.0
        self.assertTrue(cz(r, {"zoom": first, "x": 160, "y": 111, "target": "k0"})["counted_as_miss"])
        t[0] = 2.0
        c = cz(r, {"zoom": old, "x": 164, "y": 111, "target": "k0"})
        self.assertEqual(c["reason"], "zoom_before_miss")
        self.assertEqual(len(s.clicks), 1)

    def test_zoom_click_honours_preview_true(self):
        s = KeypadScreen()
        r = ZoomRoute(s.capture, s.click, None, clock=lambda: 0.0, sleep=lambda x: None)
        c = r.zoom_click({"x": 716, "y": 411, "shot_width": 1280, "shot_height": 720, "preview": True})
        self.assertEqual(c["result"], "needs_confirm")
        self.assertEqual(c["reason"], "asked")
        self.assertEqual(s.clicks, [])
