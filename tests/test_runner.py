import unittest

from aimlayer.harness import runner
from aimlayer.types import AimResult, Attempt, Region


def res(outcome, clicks, first_hit=False):
    r = AimResult("x", "template", outcome, clicks=clicks, first_hit=first_hit)
    r.attempts = [Attempt(1, Region(0, 0, 1, 1), (0, 0), (0, 0), "hit")] if clicks else []
    return r


def rec(r, truth, method="five_step"):
    return runner.make_record(r, method, "r1", "template", 12, 7, truth, "s12_0", "ev")


class RecordTest(unittest.TestCase):
    def test_agreeing_hit(self):
        x = rec(res("hit", 1, True), ["s12_0"])
        self.assertTrue(x["hit"] and x["first_hit"] and not x["false_success"] and not x["verdict_mismatch"])

    def test_second_click_hit(self):
        x = rec(res("hit", 2, False), [None, "s12_0"])
        self.assertTrue(x["hit"])
        self.assertFalse(x["first_hit"])

    def test_wrong_square_turned_green_is_false_success(self):
        x = rec(res("hit", 1, True), ["s12_3"])
        self.assertFalse(x["hit"])
        self.assertFalse(x["first_hit"])
        self.assertTrue(x["false_success"])
        self.assertTrue(x["verdict_mismatch"])

    def test_outcome_never_says_hit_when_the_fixture_log_disagrees(self):
        x = rec(res("hit", 1, True), ["s12_3"])
        self.assertEqual(x["outcome"], "failed")
        self.assertIn("contradicted", x["notes"])

    def test_verified_flag_needs_a_screenshot_verdict(self):
        r = res("unverified", 1)
        r.attempts[0].verdict = "unknown"
        self.assertFalse(rec(r, [None])["verified_by_screenshot"])
        r2 = res("failed", 2)
        for a in r2.attempts:
            a.verdict = "miss"
        self.assertTrue(rec(r2, [None, None])["verified_by_screenshot"])

    def test_two_misses(self):
        x = rec(res("failed", 2), [None, None])
        self.assertFalse(x["hit"] or x["false_success"] or x["verdict_mismatch"])

    def test_hit_on_third_logged_click_does_not_count(self):
        x = rec(res("failed", 2), [None, None, "s12_0"])
        self.assertFalse(x["hit"])

    def test_env_blocked(self):
        x = rec(res("env_blocked", 0), [])
        self.assertEqual((x["attempts"], x["hit"], x["verified_by_screenshot"]), (0, False, False))

    def test_verifier_missed_a_real_hit_is_mismatch_not_hit(self):
        x = rec(res("failed", 2), ["s12_0", None])
        self.assertFalse(x["hit"])
        self.assertTrue(x["verdict_mismatch"])
        self.assertFalse(x["false_success"])

    def test_target_ordinal_counts_from_the_left_within_size(self):
        layout = [{"id": "s12_0", "size": 12, "rect": [900, 5, 12, 12]},
                  {"id": "s12_1", "size": 12, "rect": [100, 5, 12, 12]},
                  {"id": "s16_0", "size": 16, "rect": [50, 5, 16, 16]}]
        self.assertIn("ordinal=1", runner.target_for(layout, layout[1]).description)
        self.assertIn("ordinal=2", runner.target_for(layout, layout[0]).description)
        self.assertIn("ordinal=1", runner.target_for(layout, layout[2]).description)

    def test_method_order_alternates(self):
        self.assertEqual(runner.method_order(0), ["panorama", "five_step"])
        self.assertEqual(runner.method_order(1), ["five_step", "panorama"])


if __name__ == "__main__":
    unittest.main()
