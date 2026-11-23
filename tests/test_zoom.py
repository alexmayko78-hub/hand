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
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertEqual(s.clicks, [(1450, 830, "left")])
        self.assertTrue(c["changed"])
        self.assertEqual(c["change_seen_in"], ["atspi", "pixels"])
        self.assertEqual(c["verified"], "none")            # a reaction is not proof
        self.assertIn("dialog Send", c["tree_diff"]["added"])

    def test_one_click_per_zoom(self):
        s = Screen(reacts=False)
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        again = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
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
            results.append(r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110}))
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
            self.assertTrue(r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})["acted"])
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})["route"], "refused")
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
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertLess(c["pixels_changed"], 0.004)          # whole zoom: too small to see
        self.assertTrue(c["changed"])                        # the patch near the click sees it

    def test_second_try_must_be_a_new_point(self):
        s = Screen(reacts=False)
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(r.click_in_zoom({"zoom": z["zoom"], "x": 161, "y": 111})["reason"],
                         "same_point_after_miss")
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertTrue(r.click_in_zoom({"zoom": z["zoom"], "x": 168, "y": 104})["acted"])
        self.assertEqual(len(s.clicks), 2)

    def test_third_quiet_click_at_same_spot_is_refused_and_reaction_resets(self):
        s = Screen(reacts=False)
        r = self.route(s)
        for i in range(2):
            z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
            c = r.click_in_zoom({"zoom": z["zoom"], "x": 160 + i * 6, "y": 110})
            self.assertFalse(c["changed"])
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        third = r.click_in_zoom({"zoom": z["zoom"], "x": 168, "y": 112})
        self.assertEqual(third["reason"], "two_quiet_clicks_here")
        self.assertEqual(len(s.clicks), 2)
        far = r.click_in_zoom({"zoom": z["zoom"], "x": 20, "y": 20})       # another spot is fine
        self.assertTrue(far["acted"])
        s.reacts = True
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})["reason"],
                         "two_quiet_clicks_here")              # still refused: no reaction proven there

    def test_reaction_clears_the_spot(self):
        s = Screen(reacts=False)
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        s.reacts = True
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 166, "y": 108})        # re-measured point
        self.assertTrue(c["changed"])
        self.assertEqual(c["quiet_clicks_here"], 0)

    def test_stale_unknown_and_outside(self):
        s = Screen()
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        self.assertEqual(r.click_in_zoom({"zoom": z["zoom"], "x": 400, "y": 10})["reason"], "outside_zoom")
        self.assertEqual(r.click_in_zoom({"zoom": "z99", "x": 1, "y": 1})["reason"], "unknown_zoom")
        self.t = 1000.0
        self.assertEqual(r.click_in_zoom({"zoom": z["zoom"], "x": 1, "y": 1})["reason"], "zoom_stale")
        self.assertEqual(s.clicks, [])

    def test_pixels_alone_detect_change_without_tree(self):
        s = Screen()
        r = self.route(s, signature=False)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertEqual(c["change_seen_in"], ["pixels"])

    def test_change_outside_the_zoom_is_seen_on_the_whole_screen(self):
        s = Screen()
        s.capture_dialog_box = (100, 100, 900, 500)          # dialog appears far from the button
        s.capture = lambda: png(box=(100, 100, 900, 500) if s.dialog else None)
        r = self.route(s, signature=False)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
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
        self.assertFalse(r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})["changed"])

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
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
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
        c = r.click_in_zoom({"zoom": z["zoom"], "mark": m["n"]})
        self.assertEqual(s.clicks, [(1290 + m["cx"], 720 + m["cy"], "left")])
        self.assertTrue(1440 <= s.clicks[0][0] <= 1455 and 820 <= s.clicks[0][1] <= 835)
        self.assertEqual(c["mark"], m["n"])

    def test_unknown_mark_and_marks_off(self):
        s = Screen()
        r = self.route(s)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720, "marks": False})
        self.assertEqual(z["marks"], [])
        self.assertEqual(r.click_in_zoom({"zoom": z["zoom"], "mark": 1})["reason"], "unknown_mark")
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
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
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
            r.click_in_zoom({"zoom": "z1", "x": 1, "y": 1, "button": "middle"})
        with self.assertRaises(ZoomError):
            r.click_in_zoom({"zoom": "z1", "mark": "3"})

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
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertTrue(c["changed"])
        self.assertFalse(c["counted_as_miss"])
        self.assertEqual(c["waited_s"], 1.0)

    def test_no_reaction_still_a_miss_after_waiting_three_seconds(self):
        s = Screen(reacts=False)
        slept = []
        r = ZoomRoute(s.capture, s.click, None, clock=lambda: 0.0, sleep=slept.append)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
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
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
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
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110})
        self.assertFalse(c["changed"])
        self.assertTrue(c["counted_as_miss"])

    def test_click_that_reaches_another_app_is_flagged_as_covered(self):
        s = Screen()
        def sig():
            return frozenset(["app org.gnome.Nautilus", "window inbox"] if s.clicks else
                             ["app org.gnome.Nautilus", "window inbox", "toplevel org.gnome.clocks|"])
        r = self._route(s.capture, s.click, signature=sig)
        z = r.zoom({"x": 725, "y": 415, "shot_width": 1280, "shot_height": 720})
        c = r.click_in_zoom({"zoom": z["zoom"], "x": 160, "y": 110, "app": "clocks"})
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
