import unittest

from aimlayer.harness.click_stats import bucket, stats


class ClickStats(unittest.TestCase):
    def test_buckets(self):
        self.assertEqual([bucket(b) for b in (None, [12, 8], [6, 20], [24, 24], [80, 30])],
                         ["none", "<16 px", "16-23 px", "24-39 px", ">=40 px"])

    def test_counts_previews_re_aims_and_misses(self):
        rows = [
            {"type": "click_detail", "result": "needs_confirm", "zoom": "z1", "target_box": [12, 12]},
            {"type": "click_detail", "result": "needs_confirm", "zoom": "z1", "target_box": [12, 12]},
            {"type": "click_detail", "clicked": [1, 2], "confirmed": True, "counted_as_miss": False, "target_box": [12, 12]},
            {"type": "click_detail", "clicked": [3, 4], "counted_as_miss": True, "target_box": [60, 30]},
            {"type": "zoom"},
        ]
        s = stats(rows)
        self.assertEqual(s["<16 px"], {"clicks": 1, "with_reaction": 1, "misses": 0, "previews": 2,
                                        "re_aimed": 1, "confirmed": 1})
        self.assertEqual(s[">=40 px"]["misses"], 1)
        self.assertEqual(s["total"]["clicks"], 2)
