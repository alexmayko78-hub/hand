import json
import tempfile
import unittest
from pathlib import Path

from aimlayer import core
from aimlayer.core import AttemptLimitError, ClickBudget, aim
from aimlayer.evidence import Evidence
from aimlayer.fake import FakeDesktop
from aimlayer.types import (CAPTURE_FAILED, ENV_BLOCKED, FAILED, HIT, UNVERIFIED,
                            Region, Target)

TARGET = Target("T01", "close X", 16)
# target square at physical (3800..3815, 20..35); centre (3808, 28)
RECT = Region(3800, 20, 16, 16)


class ScriptedLocator:
    """coarse/measure return scripted values; measure points are crop-relative."""
    controller = "test"

    def __init__(self, coarse, measure):
        self.coarse_pts = list(coarse)
        self.measure_pts = list(measure)

    def coarse(self, full, target):
        return self.coarse_pts.pop(0)

    def measure(self, crop, target):
        return self.measure_pts.pop(0)


class FakeVerifier:
    """Decides from the fake desktop state, like a screenshot would show."""
    def __init__(self, desktop, force=None):
        self.d = desktop
        self.force = force

    def check(self, before, after_full, after_crop, target):
        return self.force or ("hit" if self.d.target_hit else "miss")


def run(desktop, locator, verifier=None, **kw):
    return aim(TARGET, locator, verifier or FakeVerifier(desktop), desktop, sleep=lambda s: None, **kw)


# coarse point on the 0.5 shot (1920x1080) for the target centre: (1904, 14)
GOOD_COARSE = (1904.0, 14.0)
# crop for coarse (1904,14)->phys(3808,28): region (3688,-92)->clamped (3600,0,240,240); centre -> crop (208, 28)
GOOD_MEASURE = (208.0, 28.0)
BAD_MEASURE = (180.0, 28.0)   # 28 px left of target: miss
BAD_MEASURE2 = (180.0, 60.0)  # a different missing point


class AimTest(unittest.TestCase):
    def setUp(self):
        self.d = FakeDesktop(target=RECT)

    def test_first_click_hit(self):
        r = run(self.d, ScriptedLocator([GOOD_COARSE], [GOOD_MEASURE]))
        self.assertEqual(r.outcome, HIT)
        self.assertTrue(r.first_hit)
        self.assertEqual(r.clicks, 1)
        self.assertEqual(self.d.clicks, [(3808, 28)])

    def test_miss_then_hit_uses_new_coordinates(self):
        r = run(self.d, ScriptedLocator([GOOD_COARSE, GOOD_COARSE], [BAD_MEASURE, GOOD_MEASURE]))
        self.assertEqual(r.outcome, HIT)
        self.assertFalse(r.first_hit)
        self.assertEqual(r.clicks, 2)
        self.assertNotEqual(self.d.clicks[0], self.d.clicks[1])

    def test_two_misses_stop_after_exactly_two_clicks(self):
        r = run(self.d, ScriptedLocator([GOOD_COARSE] * 2, [BAD_MEASURE, BAD_MEASURE2]))
        self.assertEqual(r.outcome, FAILED)
        self.assertEqual(r.clicks, 2)
        self.assertEqual(len(self.d.clicks), 2)
        self.assertFalse(r.hit)

    def test_unknown_verdict_is_unverified_not_hit(self):
        r = run(self.d, ScriptedLocator([GOOD_COARSE], [GOOD_MEASURE]), FakeVerifier(self.d, "unknown"))
        self.assertEqual(r.outcome, UNVERIFIED)
        self.assertFalse(r.hit)
        self.assertEqual(r.clicks, 1)

    def test_physical_hit_but_verifier_says_miss_is_not_hit(self):
        # the click landed, but the screenshot verdict decides, not the click
        r = run(self.d, ScriptedLocator([GOOD_COARSE] * 2, [GOOD_MEASURE, GOOD_MEASURE]),
                FakeVerifier(self.d, "miss"))
        self.assertTrue(self.d.target_hit)
        self.assertEqual(r.outcome, FAILED)

    def test_full_screenshot_failure(self):
        self.d.fail_next_screenshots = 1
        r = run(self.d, ScriptedLocator([], []))
        self.assertEqual(r.outcome, CAPTURE_FAILED)
        self.assertEqual(r.clicks, 0)
        self.assertEqual(self.d.clicks, [])

    def test_crop_failure_before_click(self):
        self.d.fail_next_screenshots = 0
        orig = self.d.screenshot
        calls = {"n": 0}

        def flaky(scale=1.0, region=None):
            calls["n"] += 1
            if calls["n"] == 2:
                from aimlayer.desktop import DesktopError
                raise DesktopError("boom")
            return orig(scale, region)
        self.d.screenshot = flaky
        r = run(self.d, ScriptedLocator([GOOD_COARSE], [GOOD_MEASURE]))
        self.assertEqual(r.outcome, CAPTURE_FAILED)
        self.assertEqual(r.clicks, 0)

    def test_verification_capture_failure_counts_click_and_is_unverified(self):
        orig = self.d.screenshot
        calls = {"n": 0}

        def flaky(scale=1.0, region=None):
            calls["n"] += 1
            if calls["n"] == 3:   # full, crop, then the post-click full shot
                from aimlayer.desktop import DesktopError
                raise DesktopError("boom")
            return orig(scale, region)
        self.d.screenshot = flaky
        r = run(self.d, ScriptedLocator([GOOD_COARSE], [GOOD_MEASURE]))
        self.assertEqual(r.outcome, UNVERIFIED)
        self.assertEqual(r.clicks, 1)

    def test_target_not_visible_first_is_env_blocked_no_click(self):
        r = run(self.d, ScriptedLocator([None], []))
        self.assertEqual(r.outcome, ENV_BLOCKED)
        self.assertEqual(r.clicks, 0)
        self.assertEqual(self.d.clicks, [])

    def test_not_visible_after_first_miss_is_unverified(self):
        r = run(self.d, ScriptedLocator([GOOD_COARSE, None], [BAD_MEASURE]))
        self.assertEqual(r.outcome, UNVERIFIED)
        self.assertEqual(r.clicks, 1)

    def test_point_outside_crop_is_rejected_without_click(self):
        for pt in [None, (999.0, 5.0), (-3.0, 5.0)]:
            d = FakeDesktop(target=RECT)
            r = run(d, ScriptedLocator([GOOD_COARSE], [pt]))
            self.assertEqual(r.outcome, UNVERIFIED)
            self.assertEqual(d.clicks, [])

    def test_click_failure_is_unverified(self):
        self.d.fail_clicks = True
        r = run(self.d, ScriptedLocator([GOOD_COARSE], [GOOD_MEASURE]))
        self.assertEqual(r.outcome, UNVERIFIED)
        self.assertFalse(r.hit)

    def test_second_attempt_with_identical_point_is_not_clicked(self):
        r = run(self.d, ScriptedLocator([GOOD_COARSE] * 2, [BAD_MEASURE, BAD_MEASURE]))
        self.assertEqual(r.outcome, FAILED)
        self.assertEqual(r.clicks, 1)
        self.assertEqual(len(self.d.clicks), 1)
        self.assertTrue(any("identical" in n for n in r.notes))

    def test_controller_timeout_is_unverified_not_env_blocked(self):
        class Dead:
            controller = "kiro"
            def coarse(self, full, target):
                raise core.LocatorError("timeout")
        r = run(self.d, Dead())
        self.assertEqual(r.outcome, UNVERIFIED)
        self.assertEqual(r.clicks, 0)

    def test_failed_click_still_records_the_attempt(self):
        self.d.fail_clicks = True
        r = run(self.d, ScriptedLocator([GOOD_COARSE], [GOOD_MEASURE]))
        self.assertEqual((r.outcome, r.clicks, len(r.attempts)), (UNVERIFIED, 1, 1))

    def test_crop_requested_in_physical_pixels_full_resolution(self):
        run(self.d, ScriptedLocator([GOOD_COARSE], [GOOD_MEASURE]))
        scale, region = self.d.shots[1]
        self.assertEqual(self.d.shots[0], (0.5, None))
        self.assertEqual(scale, 1.0)
        self.assertEqual((region.w, region.h), (240, 240))

    def test_clamped_region_is_used_for_conversion(self):
        # the crop near the top-right corner is clamped; the click must use the clamped origin
        r = run(self.d, ScriptedLocator([GOOD_COARSE], [GOOD_MEASURE]))
        self.assertEqual(r.attempts[0].region, Region(3600, 0, 240, 240))
        self.assertEqual(r.attempts[0].click_point, (3808, 28))


class BudgetTest(unittest.TestCase):
    def test_third_click_raises(self):
        b = ClickBudget()
        b.spend()
        b.spend()
        with self.assertRaises(AttemptLimitError):
            b.spend()
        self.assertEqual(core.MAX_CLICKS, 2)


class EvidenceTest(unittest.TestCase):
    def test_saves_images_and_logs_one_json_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            ev = Evidence(tmp, "run1")
            d = FakeDesktop(target=RECT)
            r = run(d, ScriptedLocator([GOOD_COARSE], [GOOD_MEASURE]), evidence=ev)
            lines = (Path(tmp) / "run1" / "aim-result.jsonl").read_text().splitlines()
            self.assertEqual(len(lines), 1)
            row = json.loads(lines[0])
            self.assertEqual(row["outcome"], "hit")
            self.assertEqual(row["controller"], "test")
            self.assertTrue(Path(r.attempts[0].after_crop_path).is_file())
            self.assertTrue(Path(r.attempts[0].before_path).is_file())


if __name__ == "__main__":
    unittest.main()
