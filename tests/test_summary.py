"""Summary maths on the fixed trial log, plus empty, malformed and load cases."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from aimlayer.harness.summary import format_report, load_rows, summarize

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

# A percent sign is allowed only inside "k/n (xx.x%)". "0/0 (n/a)" has no percent.
RATE_RE = re.compile(r"\d+/\d+ \((?:\d+\.\d%|n/a)\)")

# Fixed log from the task. Every row has controller "template".
# Columns: method, target_id, size, outcome, attempts, hit, first_hit, false_success, verdict_mismatch
FIXED = [
    ("panorama",  "s12_0", 12, "failed",      2, False, False, False, False),
    ("panorama",  "s12_1", 12, "hit",         2, True,  False, False, False),
    ("panorama",  "s16_0", 16, "hit",         1, True,  True,  False, False),
    ("panorama",  "s16_1", 16, "env_blocked", 0, False, False, False, False),
    ("five_step", "s12_0", 12, "hit",         1, True,  True,  False, False),
    ("five_step", "s12_1", 12, "hit",         1, True,  True,  False, False),
    ("five_step", "s16_0", 16, "hit",         2, True,  False, False, False),
    ("five_step", "s16_1", 16, "failed",      2, False, False, True,  True),
]

FIXED_REPORT = "\n".join([
    "template / five_step (small sample)",
    "  testable: 4",
    "  env_blocked: 0",
    "  first-click hit rate: 2/4 (50.0%)",
    "  two-click hit rate: 3/4 (75.0%)",
    "  false-success rate: 1/4 (25.0%)",
    "  size 12: n=2 first-click 2/2 (100.0%) two-click 2/2 (100.0%) false-success 0/2 (0.0%)",
    "  size 16: n=2 first-click 0/2 (0.0%) two-click 1/2 (50.0%) false-success 1/2 (50.0%)",
    "",
    "template / panorama (small sample)",
    "  testable: 3",
    "  env_blocked: 1",
    "  first-click hit rate: 1/3 (33.3%)",
    "  two-click hit rate: 2/3 (66.7%)",
    "  false-success rate: 0/3 (0.0%)",
    "  size 12: n=2 first-click 0/2 (0.0%) two-click 1/2 (50.0%) false-success 0/2 (0.0%)",
    "  size 16: n=1 first-click 1/1 (100.0%) two-click 1/1 (100.0%) false-success 0/1 (0.0%)",
    "",
    "verdict_mismatch:",
    "  template five_step s16_1 n/a",
]) + "\n"


def fixed_rows():
    rows = []
    for method, target_id, size, outcome, attempts, hit, first_hit, false_success, mismatch in FIXED:
        rows.append({
            "controller": "template",
            "method": method,
            "target_id": target_id,
            "size": size,
            "outcome": outcome,
            "attempts": attempts,
            "hit": hit,
            "first_hit": first_hit,
            "false_success": false_success,
            "verdict_mismatch": mismatch,
        })
    return rows


def group_for(summary, method, controller="template"):
    found = [g for g in summary["groups"] if g["controller"] == controller and g["method"] == method]
    if len(found) != 1:
        raise AssertionError(found)
    return found[0]


def assert_rates_carry_counts(test, report):
    test.assertNotIn("%", RATE_RE.sub("", report))


class SummaryTest(unittest.TestCase):
    def test_fixed_log_rates(self):
        summary = summarize(fixed_rows())
        panorama = group_for(summary, "panorama")
        five = group_for(summary, "five_step")

        self.assertEqual(panorama["testable"], 3)
        self.assertEqual(panorama["env_blocked"], 1)
        self.assertEqual(panorama["first_hit"], 1)
        self.assertEqual(panorama["two_click"], 2)
        self.assertEqual(panorama["false_success"], 0)
        self.assertEqual(panorama["by_size"][12]["n"], 2)
        self.assertEqual(panorama["by_size"][12]["first_hit"], 0)
        self.assertEqual(panorama["by_size"][12]["two_click"], 1)
        self.assertEqual(panorama["by_size"][16]["n"], 1)
        self.assertEqual(panorama["by_size"][16]["first_hit"], 1)
        self.assertEqual(panorama["by_size"][16]["two_click"], 1)

        self.assertEqual(five["testable"], 4)
        self.assertEqual(five["env_blocked"], 0)
        self.assertEqual(five["first_hit"], 2)
        self.assertEqual(five["two_click"], 3)
        self.assertEqual(five["false_success"], 1)
        self.assertEqual(five["by_size"][12]["n"], 2)
        self.assertEqual(five["by_size"][12]["first_hit"], 2)
        self.assertEqual(five["by_size"][12]["two_click"], 2)
        self.assertEqual(five["by_size"][16]["n"], 2)
        self.assertEqual(five["by_size"][16]["first_hit"], 0)
        self.assertEqual(five["by_size"][16]["two_click"], 1)

        self.assertEqual(summary["mismatches"], [("template", "five_step", "s16_1", None)])
        self.assertEqual(summary["skipped"], 0)

        report = format_report(summary)
        self.assertEqual(report, FIXED_REPORT)
        self.assertEqual(report.count("(small sample)"), 2)
        assert_rates_carry_counts(self, report)

    def test_empty_input(self):
        summary = summarize([])
        self.assertEqual(summary["groups"], [])
        self.assertEqual(summary["mismatches"], [])
        self.assertEqual(summary["skipped"], 0)
        report = format_report(summary)
        self.assertEqual(report, "no trials\n")
        self.assertNotIn("skipped", report)
        self.assertNotIn("%", report)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "trials.jsonl").write_text("\n   \n", encoding="utf-8")
            self.assertEqual(load_rows([tmp]), [])
            self.assertEqual(format_report(summarize(load_rows([tmp]))), "no trials\n")

    def test_missing_outcome_is_skipped_and_counted(self):
        rows = [
            {
                "controller": "template", "method": "panorama", "outcome": "hit",
                "size": 12, "hit": True, "first_hit": True, "false_success": False,
            },
            {"controller": "template", "method": "panorama", "size": 12, "hit": True},
            {"controller": "template", "outcome": "hit"},
            {"method": "panorama", "outcome": "hit"},
            {"controller": "template", "method": "panorama", "outcome": None},
        ]
        summary = summarize(rows)
        self.assertEqual(summary["skipped"], 4)
        self.assertEqual(len(summary["groups"]), 1)
        self.assertEqual(summary["groups"][0]["testable"], 1)
        self.assertEqual(summary["groups"][0]["first_hit"], 1)
        report = format_report(summary)
        self.assertIn("skipped 4 malformed rows", report)
        assert_rates_carry_counts(self, report)

    def test_load_rows_reads_directory_recursively(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "batch" / "run-a"
            nested.mkdir(parents=True)
            top = {
                "controller": "template", "method": "panorama", "target_id": "s12_0",
                "size": 12, "outcome": "hit", "hit": True, "first_hit": True,
                "false_success": False,
            }
            deep = {
                "controller": "template", "method": "five_step", "target_id": "s16_1",
                "size": 16, "outcome": "failed", "hit": False, "first_hit": False,
                "false_success": True, "verdict_mismatch": True, "seed": 7,
            }
            (root / "trials.jsonl").write_text(
                "\n" + json.dumps(top) + "\n\nnot json\n", encoding="utf-8",
            )
            (nested / "trials.jsonl").write_text(json.dumps(deep) + "\n", encoding="utf-8")
            (nested / "notes.jsonl").write_text(
                json.dumps({"controller": "other", "method": "panorama", "outcome": "hit"}) + "\n",
                encoding="utf-8",
            )

            rows = load_rows([str(root)])
            self.assertEqual(rows.count({}), 1)
            self.assertCountEqual(
                [(row.get("method"), row.get("target_id")) for row in rows if row],
                [("panorama", "s12_0"), ("five_step", "s16_1")],
            )
            self.assertNotIn("other", [row.get("controller") for row in rows])
            summary = summarize(rows)
            self.assertEqual(summary["skipped"], 1)
            self.assertIn("skipped 1 malformed rows", format_report(summary))

            direct = load_rows([str(nested / "trials.jsonl")])
            self.assertEqual(direct, [deep])

            both = load_rows([str(root / "trials.jsonl"), str(nested / "trials.jsonl")])
            self.assertEqual(
                [row.get("target_id") for row in both],
                ["s12_0", None, "s16_1"],
            )

    def test_zero_testable_prints_na(self):
        rows = [{
            "controller": "template", "method": "panorama", "outcome": "env_blocked",
            "size": 12, "hit": True, "first_hit": True, "false_success": True,
        }]
        summary = summarize(rows)
        group = summary["groups"][0]
        self.assertEqual(group["testable"], 0)
        self.assertEqual(group["env_blocked"], 1)
        self.assertEqual(group["first_hit"], 0)
        self.assertEqual(group["two_click"], 0)
        self.assertEqual(group["false_success"], 0)
        self.assertEqual(group["by_size"][12]["n"], 0)
        report = format_report(summary)
        self.assertIn("first-click hit rate: 0/0 (n/a)", report)
        self.assertIn("two-click hit rate: 0/0 (n/a)", report)
        self.assertIn("false-success rate: 0/0 (n/a)", report)
        self.assertIn("(small sample)", report)
        self.assertNotIn("%", report)

    def test_null_size_is_printed_as_na(self):
        rows = [{
            "controller": "template", "method": "panorama", "outcome": "failed",
            "size": None, "hit": False, "first_hit": False, "false_success": False,
        }]
        summary = summarize(rows)
        self.assertEqual(summary["groups"][0]["by_size"][None]["n"], 1)
        report = format_report(summary)
        self.assertIn(
            "size n/a: n=1 first-click 0/1 (0.0%) two-click 0/1 (0.0%) false-success 0/1 (0.0%)",
            report,
        )
        assert_rates_carry_counts(self, report)

    def test_small_sample_note_is_only_below_twenty(self):
        def rows(count):
            return [{
                "controller": "template", "method": "panorama", "outcome": "hit",
                "size": 32, "hit": True, "first_hit": False, "false_success": False,
            } for _ in range(count)]

        small = format_report(summarize(rows(19)))
        large = format_report(summarize(rows(20)))
        self.assertIn("template / panorama (small sample)", small)
        self.assertIn("template / panorama\n", large)
        self.assertNotIn("(small sample)", large)
        self.assertIn("two-click hit rate: 20/20 (100.0%)", large)
        assert_rates_carry_counts(self, small)
        assert_rates_carry_counts(self, large)

    def test_cli_prints_fixed_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            nested = Path(tmp) / "run"
            nested.mkdir()
            text = "\n".join(json.dumps(row) for row in fixed_rows()) + "\n"
            (nested / "trials.jsonl").write_text(text, encoding="utf-8")
            env = os.environ.copy()
            env["PYTHONPATH"] = str(SRC)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            proc = subprocess.run(
                [sys.executable, "-m", "aimlayer.harness.summary", tmp],
                check=False, capture_output=True, text=True, env=env, cwd=str(ROOT),
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, FIXED_REPORT)
        assert_rates_carry_counts(self, proc.stdout)
