import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from aimlayer.harness.interactive import FileLocator
from aimlayer.types import Shot, Target


def answer(d, n, body, delay=0.1):
    def run():
        time.sleep(delay)
        (Path(d) / f"resp-{n:04d}.json").write_text(json.dumps(body))
    threading.Thread(target=run).start()


class InteractiveTest(unittest.TestCase):
    def test_round_trip_and_request_content(self):
        with tempfile.TemporaryDirectory() as d:
            loc = FileLocator("kiro", d, timeout_s=5, poll_s=0.02)
            answer(d, 1, {"x": 10.5, "y": 20})
            shot = Shot(b"png", 100, 50, 200, 100)
            self.assertEqual(loc.coarse(shot, Target("t", "the 12px square", 12)), (10.5, 20.0))
            req = json.loads((Path(d) / "req-0001.json").read_text())
            self.assertEqual((req["kind"], req["image_size"]), ("coarse", [100, 50]))
            self.assertNotIn("rect", json.dumps(req))

    def test_none_answer(self):
        with tempfile.TemporaryDirectory() as d:
            loc = FileLocator("grok", d, timeout_s=5, poll_s=0.02)
            answer(d, 1, {"none": True})
            self.assertIsNone(loc.measure(Shot(b"p", 10, 10, 10, 10), Target("t", "x")))

    def test_timeout_raises_locator_error_not_none(self):
        from aimlayer.core import LocatorError
        with tempfile.TemporaryDirectory() as d:
            loc = FileLocator("muse", d, timeout_s=0.2, poll_s=0.02)
            with self.assertRaises(LocatorError):
                loc.coarse(Shot(b"p", 10, 10, 10, 10), Target("t", "x"))

    def test_malformed_answer_is_ignored_until_a_valid_one_arrives(self):
        with tempfile.TemporaryDirectory() as d:
            loc = FileLocator("kiro", d, timeout_s=5, poll_s=0.02)
            (Path(d) / "resp-0001.json").write_text(json.dumps({"x": 1}))   # no y
            answer(d, 1, {"x": 3, "y": 4}, delay=0.3)
            self.assertEqual(loc.coarse(Shot(b"p", 10, 10, 10, 10), Target("t", "x")), (3.0, 4.0))

    def test_stale_answers_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "resp-0001.json").write_text("{}")
            with self.assertRaises(ValueError):
                FileLocator("kiro", d)

    def test_rejects_unknown_controller_label(self):
        with self.assertRaises(ValueError):
            FileLocator("template", "/tmp/x")


if __name__ == "__main__":
    unittest.main()
