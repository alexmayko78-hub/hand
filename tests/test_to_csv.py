import csv
import tempfile
import unittest
from pathlib import Path

from aimlayer.harness import to_csv


def trial(**kw):
    base = dict(run_id="r1", datetime="2026-11-14T16:00:00", controller="template",
                method="five_step", target_id="s12_0", size=12, seed=7, outcome="hit",
                attempts=1, hit=True, first_hit=True, claimed_success=True,
                false_success=False, truth_hit=True, verdict_mismatch=False,
                verified_by_screenshot=True, evidence="testset/evidence/r1", notes="")
    base.update(kw)
    return base


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class ToCsvTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.csv = Path(self.tmp.name) / "results.csv"

    def tearDown(self):
        self.tmp.cleanup()

    def test_creates_header_exactly_as_spec(self):
        to_csv.append_rows([trial()], self.csv)
        first = self.csv.read_text().splitlines()[0]
        self.assertEqual(first, "datetime,method,target_id,attempts,hit,first_hit,false_success,verified_by_screenshot,notes")

    def test_row_values(self):
        to_csv.append_rows([trial()], self.csv)
        r = read(self.csv)[0]
        self.assertEqual((r["method"], r["target_id"], r["attempts"], r["hit"], r["first_hit"],
                          r["false_success"], r["verified_by_screenshot"]),
                         ("five_step", "s12_0", "1", "1", "1", "0", "1"))
        self.assertTrue(r["notes"].startswith("controller=template"))

    def test_env_blocked_row(self):
        to_csv.append_rows([trial(outcome="env_blocked", attempts=0, hit=False, first_hit=False,
                                  verified_by_screenshot=False, notes="window not visible")], self.csv)
        r = read(self.csv)[0]
        self.assertEqual((r["attempts"], r["hit"], r["first_hit"], r["verified_by_screenshot"]), ("0", "0", "0", "0"))
        self.assertTrue(r["notes"].startswith("controller=template; env_blocked: window not visible; run=r1"))

    def test_false_success_and_mismatch_recorded(self):
        to_csv.append_rows([trial(outcome="failed", hit=False, first_hit=False, false_success=True,
                                  verdict_mismatch=True, attempts=2)], self.csv)
        r = read(self.csv)[0]
        self.assertEqual(r["false_success"], "1")
        self.assertIn("verdict_mismatch=1", r["notes"])
        self.assertIn("claimed=1", r["notes"])

    def test_append_only_and_no_duplicates(self):
        rows = [trial(), trial(method="panorama")]
        self.assertEqual(to_csv.append_rows(rows, self.csv), 2)
        self.assertEqual(to_csv.append_rows(rows, self.csv), 0)       # same log again
        self.assertEqual(to_csv.append_rows([trial(target_id="s16_0")], self.csv), 1)
        self.assertEqual(len(read(self.csv)), 3)
        self.assertEqual(self.csv.read_text().count("datetime,method"), 1)

    def test_existing_rows_untouched(self):
        self.csv.write_text(",".join(to_csv.HEADER) + "\nold,row,T01,1,1,1,0,1,manual\n")
        to_csv.append_rows([trial()], self.csv)
        self.assertIn("old,row,T01,1,1,1,0,1,manual", self.csv.read_text())

    def test_same_target_different_run_is_kept(self):
        to_csv.append_rows([trial(run_id="r1")], self.csv)
        to_csv.append_rows([trial(run_id="r2")], self.csv)
        self.assertEqual(len(read(self.csv)), 2)

    def test_header_written_only_when_missing(self):
        self.csv.write_text(",".join(to_csv.HEADER) + "\n")
        to_csv.append_rows([trial()], self.csv)
        self.assertEqual(self.csv.read_text().count("datetime,method"), 1)


if __name__ == "__main__":
    unittest.main()
