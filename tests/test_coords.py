import unittest

from aimlayer import coords
from aimlayer.types import Region, Shot


def shot(w, h, pw=3840, ph=2160):
    return Shot(b"", w, h, pw, ph)


class CoordsTest(unittest.TestCase):
    def test_coarse_half_scale(self):
        self.assertEqual(coords.coarse_to_physical(1905, 20, shot(1920, 1080)), (3810, 40))

    def test_coarse_uses_real_ratio_not_half(self):
        # a 0.25-scale shot must not be treated as 0.5
        self.assertEqual(coords.coarse_to_physical(100, 50, shot(960, 540)), (400, 200))

    def test_coarse_full_scale(self):
        self.assertEqual(coords.coarse_to_physical(7, 9, shot(3840, 2160)), (7, 9))

    def test_centered_region(self):
        self.assertEqual(coords.centered_region(1000, 500, 240, 240), Region(880, 380, 240, 240))

    def test_clamp_shifts_and_keeps_size(self):
        r = coords.clamp_region(Region(3690, -80, 240, 240), 3840, 2160)
        self.assertEqual(r, Region(3600, 0, 240, 240))

    def test_clamp_inside_unchanged(self):
        r = Region(10, 10, 100, 100)
        self.assertEqual(coords.clamp_region(r, 3840, 2160), r)

    def test_clamp_larger_than_screen_shrinks(self):
        self.assertEqual(coords.clamp_region(Region(0, 0, 5000, 100), 3840, 2160), Region(0, 0, 3840, 100))

    def test_clamp_rejects_empty(self):
        with self.assertRaises(ValueError):
            coords.clamp_region(Region(0, 0, 0, 10), 100, 100)

    def test_design_worked_example(self):
        # design.md: crop region (3690, 0, 150, 160), measured (124, 11) -> (3814, 11)
        self.assertEqual(coords.crop_to_physical(124, 11, Region(3690, 0, 150, 160)), (3814, 11))

    def test_crop_to_physical_rounds_half_up(self):
        self.assertEqual(coords.crop_to_physical(10.5, 0.5, Region(100, 200, 50, 50)), (111, 201))

    def test_crop_rejects_outside(self):
        for pt in [(-1, 5), (5, -1), (50, 5), (5, 50)]:
            with self.assertRaises(ValueError):
                coords.crop_to_physical(*pt, Region(0, 0, 50, 50))

    def test_last_half_pixel_stays_inside_the_crop(self):
        r = Region(100, 50, 240, 240)
        self.assertEqual(coords.crop_to_physical(239.5, 239.9, r), (339, 289))
        self.assertEqual(coords.crop_to_physical(239.4, 0, r), (339, 50))

    def test_round_half_up_is_public(self):
        self.assertEqual([coords.round_half_up(v) for v in (20.5, 308.5, 1.5, 0.49)], [21, 309, 2, 0])

    def test_round_trip_pipeline(self):
        # target centre at physical (3814, 11); coarse guess on 0.5 shot near it
        full = shot(1920, 1080)
        px, py = coords.coarse_to_physical(1906, 6, full)       # (3812, 12)
        region = coords.clamp_region(coords.centered_region(px, py, 240, 240), 3840, 2160)
        self.assertEqual(region, Region(3600, 0, 240, 240))
        self.assertEqual(coords.crop_to_physical(214, 11, region), (3814, 11))


if __name__ == "__main__":
    unittest.main()
