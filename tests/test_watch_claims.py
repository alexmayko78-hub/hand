import tempfile
import unittest
from pathlib import Path

from aimlayer.harness import gate6


class ClaimTargetTest(unittest.TestCase):
    """Codex review 2026-11-27: unknown ids, order, repeats, rows after the last task."""

    def setUp(self):
        self.ids, gate6.IDS = gate6.IDS, ["R1", "R2", "R3"]
        self.tmp = tempfile.TemporaryDirectory()
        self.pdir = Path(self.tmp.name)
        (self.pdir / "evidence").mkdir()

    def tearDown(self):
        gate6.IDS = self.ids
        self.tmp.cleanup()

    def test_named_unknown_marker_repeat_and_extra(self):
        done = set()
        t = gate6._claim_target({"task": "R2"}, True, done, self.pdir)
        self.assertEqual(t, "R2"); done.add(t)
        self.assertTrue(gate6._claim_target({"task": "R9"}, True, done, self.pdir).startswith("unknown-R9-"))
        self.assertEqual(gate6._claim_target({}, False, done, self.pdir), "R1")      # next unclaimed
        done.add("R1")
        self.assertTrue(gate6._claim_target({"task": "R2"}, True, done, self.pdir).startswith("R2-again-"))
        done.add("R3")
        self.assertTrue(gate6._claim_target({}, False, done, self.pdir).startswith("extra-"))


if __name__ == "__main__":
    unittest.main()
