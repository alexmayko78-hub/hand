import io
import unittest

from PIL import Image, ImageDraw

from aimlayer.core import aim
from aimlayer.fake import FakeDesktop
from aimlayer.harness import template as T
from aimlayer.harness.panorama import panorama_aim
from aimlayer.types import Region, Shot, Target


def png(img):
    b = io.BytesIO()
    img.save(b, format="PNG")
    return b.getvalue()


def screen(squares, w=800, h=400, color=T.RED):
    img = Image.new("RGB", (w, h), (128, 128, 128))
    d = ImageDraw.Draw(img)
    for (x, y, s) in squares:
        d.rectangle([x, y, x + s - 1, y + s - 1], fill=color)
    return img


class TemplateTest(unittest.TestCase):
    def test_blob_centre_and_size(self):
        blobs = T.find_blobs(png(screen([(100, 50, 16)])), T.RED)
        self.assertEqual(len(blobs), 1)
        self.assertAlmostEqual(blobs[0]["cx"], 108.0)
        self.assertAlmostEqual(blobs[0]["cy"], 58.0)
        self.assertEqual((blobs[0]["w"], blobs[0]["h"]), (16, 16))

    def test_ordinal_from_the_left_and_size_filter(self):
        img = screen([(300, 50, 16), (100, 80, 16), (200, 200, 24), (500, 60, 16)])
        full = Shot(png(img), 800, 400, 800, 400)
        loc = T.TemplateLocator()
        t2 = Target("a", T.target_description(16, 2), 16)
        x, y = loc.coarse(full, t2)
        self.assertAlmostEqual(x, 308.0)
        t4 = Target("b", T.target_description(16, 4), 16)
        self.assertIsNone(loc.coarse(full, t4))       # only three 16 px squares
        t1_24 = Target("c", T.target_description(24, 1), 24)
        self.assertAlmostEqual(loc.coarse(full, t1_24)[0], 212.0)

    def test_coarse_on_half_scale_shot(self):
        img = screen([(300, 100, 16)], 800, 400).resize((400, 200), Image.LANCZOS)
        full = Shot(png(img), 400, 200, 800, 400)
        x, y = T.TemplateLocator().coarse(full, Target("a", T.target_description(16, 1), 16))
        self.assertAlmostEqual(x, 154.0, delta=1.0)    # 308 / 2
        self.assertAlmostEqual(y, 54.0, delta=1.0)

    def test_measure_picks_nearest_to_centre(self):
        img = screen([(10, 10, 16), (90, 90, 16)], 200, 200)
        crop = Shot(png(img), 200, 200, 3840, 2160, region=Region(0, 0, 200, 200))
        x, y = T.TemplateLocator().measure(crop, Target("a", T.target_description(16, 1), 16))
        self.assertAlmostEqual(x, 98.0)

    def test_noise_changes_label_and_is_seeded(self):
        a = T.TemplateLocator(sigma=1.5, seed=3)
        b = T.TemplateLocator(sigma=1.5, seed=3)
        self.assertEqual(a.controller, "template-sim1.5")
        self.assertEqual(T.TemplateLocator().controller, "template")
        self.assertEqual(a._noise(), b._noise())

    def test_verifier_green_means_hit(self):
        t = Target("a", T.target_description(16, 1), 16)
        hit = Shot(png(screen([(50, 50, 16)], 200, 200, T.GREEN)), 200, 200, 3840, 2160, region=Region(0, 0, 200, 200))
        miss = Shot(png(screen([(50, 50, 16)], 200, 200, T.RED)), 200, 200, 3840, 2160, region=Region(0, 0, 200, 200))
        v = T.ColourVerifier()
        red_full = Shot(png(screen([(50, 50, 16)], 200, 200, T.RED)), 200, 200, 200, 200)
        green_full = Shot(png(screen([(50, 50, 16)], 200, 200, T.GREEN)), 200, 200, 200, 200)
        two_green = Shot(png(screen([(50, 50, 16), (120, 120, 16)], 200, 200, T.GREEN)), 200, 200, 200, 200)
        self.assertEqual(v.check(red_full, green_full, hit, t), "hit")
        self.assertEqual(v.check(red_full, red_full, miss, t), "miss")
        # a square that was already green before the click is not this click's hit
        self.assertEqual(v.check(green_full, green_full, hit, t), "miss")
        self.assertEqual(v.check(green_full, two_green, hit, t), "hit")


class PanoramaTest(unittest.TestCase):
    TARGET = Target("T", "x", 16)

    class Loc:
        controller = "test"
        def __init__(self, pts):
            self.pts = list(pts)
        def coarse(self, full, target):
            return self.pts.pop(0)

    class Ver:
        def __init__(self, d):
            self.d = d
        def check(self, b, af, ac, t):
            assert ac is None          # panorama never crops
            return "hit" if self.d.target_hit else "miss"

    def go(self, d, pts):
        return panorama_aim(self.TARGET, self.Loc(pts), self.Ver(d), d, sleep=lambda s: None)

    def test_hit_first_click_no_crop_requests(self):
        d = FakeDesktop(target=Region(3800, 20, 16, 16))
        r = self.go(d, [(1904, 14)])
        self.assertEqual(r.outcome, "hit")
        self.assertTrue(r.first_hit)
        self.assertEqual(d.clicks, [(3808, 28)])
        self.assertTrue(all(region is None for _, region in d.shots))

    def test_two_misses_stop_at_two_clicks(self):
        d = FakeDesktop(target=Region(3800, 20, 16, 16))
        r = self.go(d, [(1800, 14), (1801, 14)])
        self.assertEqual((r.outcome, r.clicks), ("failed", 2))
        self.assertEqual(len(d.clicks), 2)

    def test_guess_outside_the_screen_is_not_clicked(self):
        d = FakeDesktop(target=Region(3800, 20, 16, 16))
        r = self.go(d, [(10000, 10000)])
        self.assertEqual((r.outcome, r.clicks), ("unverified", 0))
        self.assertEqual(d.clicks, [])

    def test_second_identical_guess_is_not_clicked(self):
        d = FakeDesktop(target=Region(3800, 20, 16, 16))
        r = self.go(d, [(1800, 14), (1800, 14)])
        self.assertEqual((r.outcome, r.clicks), ("failed", 1))

    def test_not_visible_is_env_blocked(self):
        d = FakeDesktop(target=Region(3800, 20, 16, 16))
        r = self.go(d, [None])
        self.assertEqual((r.outcome, r.clicks), ("env_blocked", 0))
        self.assertEqual(d.clicks, [])


if __name__ == "__main__":
    unittest.main()
