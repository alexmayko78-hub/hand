import json
import tempfile
import unittest
from pathlib import Path

from aimlayer.harness import muse_rig as R


def row(t, **kw):
    d = {"time": "2026-11-14T10:00:00+00:00", "epoch": t, "op": "input", "type": "click"}
    d.update(kw)
    return d


def move(t, x, y):
    return {"epoch": t, "op": "input", "type": "move", "x": x, "y": y}


def shot(t, region=None):
    d = {"epoch": t, "op": "screenshot"}
    if region:
        d["region"] = region
    return d


class RigTest(unittest.TestCase):
    def test_plan_has_both_methods_per_target_and_alternates(self):
        p = R.plan()
        self.assertEqual(len(p), 2 * len(R.TARGETS))
        for t in R.TARGETS:
            self.assertEqual(sorted(m for (tt, m) in p if tt[0] == t[0]), ["five_step", "panorama"])
        self.assertNotEqual(p[0][1], p[2][1])

    def test_claim_click_is_not_counted_as_a_target_click(self):
        rows = [shot(1), move(9, 500, 500), row(10), move(19, 600, 600), row(20), move(29, 1122, 1344), row(30)]
        self.assertEqual(R.analyse(rows)["target_clicks"], 2)

    def test_repeated_claim_clicks_are_not_target_clicks(self):
        rows = [move(9, 1500, 500), row(10), move(29, 1122, 1344), row(30), move(31, 1122, 1344), row(32)]
        self.assertEqual(R.analyse(rows)["target_clicks"], 1)

    def test_no_claim_counts_every_click(self):
        a = R.analyse([row(10), row(20)], claim_epoch=None)
        self.assertEqual(a["target_clicks"], 2)

    def test_region_shots_before_first_click(self):
        rows = [shot(1), shot(2, {"x": 1}), row(5), shot(6, {"x": 1})]
        a = R.analyse(rows, None)
        self.assertEqual((a["region_shots_before_first_click"], a["full_shots_before_first_click"], a["region_shots_total"]),
                         (1, 1, 2))

    def test_compliance_flags(self):
        ok_five = R.analyse([shot(1, {"x": 1}), row(5)], None)
        self.assertEqual(R.compliance("five_step", ok_five), "ok")
        self.assertIn("no region crop", R.compliance("five_step", R.analyse([shot(1), row(5)], None)))
        self.assertIn("region crops in panorama", R.compliance("panorama", ok_five))
        a = R.analyse([shot(1), row(5), {"epoch": 6, "op": "click_element"}, {"epoch": 7, "op": "input", "type": "key"}], None)
        c = R.compliance("panorama", a)
        self.assertIn("click_element", c)
        self.assertIn("keyboard", c)
        self.assertIn("limit is 2", R.compliance("panorama", R.analyse([shot(1), row(2), row(3), row(4)], None)))

    def test_finalize_builds_rows_and_never_trusts_the_claim(self):
        with tempfile.TemporaryDirectory() as d:
            rd = Path(d) / "runs" / "r1"
            rd.mkdir(parents=True)
            base = {"run_id": "r1", "size": 28, "controller": "muse", "target": "x", "hit_looks_like": "y", "snapshots": [],
                    "outcome": "claimed", "compliance": "ok", "stray_backdrop_clicks": [], "duration_s": 5}
            rows = [
                {**base, "k": 1, "target_id": "T09", "method": "panorama", "evidence": "/e/01-T09-panorama", "claim": "success",
                 "audit": {"target_clicks": 1}},
                {**base, "k": 2, "target_id": "T09", "method": "five_step", "evidence": "/e/02-T09-five_step", "claim": "success",
                 "audit": {"target_clicks": 2}},
                {**base, "k": 3, "target_id": "T02", "method": "panorama", "evidence": "/e/03-T02-panorama", "claim": "failed",
                 "audit": {"target_clicks": 3}},
                {**base, "k": 4, "target_id": "T14", "method": "panorama", "evidence": "/e/04-T14-panorama",
                 "outcome": "env_blocked", "notes": "app running"},
            ]
            (rd / "pending.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            (rd / "verdicts.json").write_text(json.dumps({
                "01-T09-panorama": {"after_click_1": "miss", "final": "miss"},        # claimed success, was a miss
                "02-T09-five_step": {"after_click_1": "miss", "final": "hit"},        # hit on the second click
                "03-T02-panorama": {"after_click_1": "miss", "final": "hit"},         # hit only after 3 clicks
            }))
            R.finalize("r1", Path(d))
            out = {json.loads(l)["k"]: json.loads(l) for l in (rd / "trials.jsonl").read_text().splitlines()}
            self.assertTrue(out[1]["false_success"] and not out[1]["hit"])
            self.assertTrue(out[2]["hit"] and not out[2]["first_hit"] and out[2]["attempts"] == 2)
            self.assertFalse(out[3]["hit"])                         # a third click does not count
            self.assertEqual(out[4]["attempts"], 0)
            csv_text = (Path(d) / "results.csv").read_text()
            self.assertIn("controller=muse", csv_text)
            self.assertEqual(len(csv_text.strip().splitlines()), 5)
            R.finalize("r1", Path(d))                                # twice: no duplicate rows
            self.assertEqual(len((Path(d) / "results.csv").read_text().strip().splitlines()), 5)


if __name__ == "__main__":
    unittest.main()
