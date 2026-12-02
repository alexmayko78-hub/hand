import unittest

from aimlayer.claim import ClaimError, claim
from aimlayer.zoom import ZoomRoute

from test_zoom import keys_png


class ClaimTest(unittest.TestCase):
    def setUp(self):
        self.t = [0.0]
        self.r = ZoomRoute(keys_png, lambda x, y, b: None, None, clock=lambda: self.t[0],
                           sleep=lambda s: None)

    def _zoom(self):
        return self.r.zoom({"x": 716, "y": 423, "shot_width": 1280, "shot_height": 720})["zoom"]

    def _click(self, shot=False):
        z = self._zoom()
        self.t[0] += 1
        c = self.r.click_in_zoom({"zoom": z, "mark": 1, "shot": shot})
        if c.get("result") == "needs_confirm":
            c = self.r.click_in_zoom({"zoom": z, "confirm": True, "shot": shot})
        self.t[0] += 1
        return c

    def test_done_without_evidence_is_refused(self):
        self._click()
        c = claim(self.r, {"task": "R1", "status": "done"})
        self.assertFalse(c["recorded"])
        self.assertEqual(c["reason"], "no_evidence")

    def test_zoom_taken_before_the_last_click_is_not_evidence(self):
        z = self._zoom()
        self.t[0] += 1
        self._click()
        c = claim(self.r, {"task": "R1", "status": "done", "evidence": [{"zoom": z, "reads": "56"}]})
        self.assertEqual(c["reason"], "evidence_before_last_click")

    def test_zoom_after_the_last_click_is_recorded_and_saved(self):
        self._click()
        z = self._zoom()
        saved = []
        c = claim(self.r, {"task": "R1", "status": "done", "evidence": [{"zoom": z, "reads": "7×8 = 56"}]},
                  save=lambda png, task, ref: saved.append((task, ref)) or "/x/%s.png" % ref)
        self.assertTrue(c["recorded"])
        self.assertEqual(c["evidence"][0]["saved"], "/x/%s.png" % z)
        self.assertTrue(c["evidence"][0]["after_last_click"])
        self.assertEqual(saved, [("R1", z)])

    def test_shot_returned_with_the_click_counts(self):
        c = self._click(shot=True)
        sid = c["shot"]["shot_id"]
        r = claim(self.r, {"task": "R2", "status": "done", "evidence": [{"shot": sid, "reads": "21"}]})
        self.assertTrue(r["recorded"])

    def test_unknown_id_is_refused_for_done(self):
        self._click()
        c = claim(self.r, {"task": "R1", "status": "done", "evidence": [{"zoom": "z99", "reads": "x"}]})
        self.assertEqual(c["reason"], "evidence_not_found")

    def test_failed_and_unverified_need_no_evidence(self):
        self._click()
        for st in ("failed", "unverified"):
            self.assertTrue(claim(self.r, {"task": "R3", "status": st, "limitation": "popover hidden"})["recorded"])

    def test_bad_requests(self):
        for req in ({"status": "done"}, {"task": "R1", "status": "ok"},
                    {"task": "R1", "status": "done", "evidence": [{"zoom": "z1"}]},
                    {"task": "R1", "status": "done", "evidence": [{"zoom": "z1", "reads": ""}]}):
            with self.assertRaises(ClaimError):
                claim(self.r, req)

    def test_a_key_after_the_evidence_makes_it_stale(self):
        self._click()
        z = self._zoom()
        self.t[0] += 1
        self.r.note_act()                    # the helper calls this for keys, typing, do
        c = claim(self.r, {"task": "R1", "status": "done", "evidence": [{"zoom": z, "reads": "9"}]})
        self.assertEqual(c["reason"], "evidence_before_last_click")

    def test_ids_are_not_guessable(self):
        z = self._zoom()
        self.assertRegex(z, r"^z\d+-[0-9a-f]{16}$")
        self.assertNotEqual(z.split("-")[1], self._zoom().split("-")[1])


if __name__ == "__main__":
    unittest.main()
