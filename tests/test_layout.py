import contextlib
import io
import json
import math
import tempfile
import unittest
from pathlib import Path

from aimlayer.harness.layout import SIZES, generate_layout

SCREEN_W = 2560
SCREEN_H = 1440
MARGIN = 100
MIN_GAP = 60


def axis_gap(origin_a, length_a, origin_b, length_b):
    end_a = origin_a + length_a
    end_b = origin_b + length_b
    if end_a <= origin_b:
        return origin_b - end_a
    if end_b <= origin_a:
        return origin_a - end_b
    return -(min(end_a, end_b) - max(origin_a, origin_b))


def edge_gap(a, b):
    """Euclidean edge distance. Negative when the rectangle areas overlap."""
    dx = axis_gap(a[0], a[2], b[0], b[2])
    dy = axis_gap(a[1], a[3], b[1], b[3])
    if dx < 0 and dy < 0:
        return float(max(dx, dy))
    if dx < 0:
        return float(dy)
    if dy < 0:
        return float(dx)
    return math.hypot(dx, dy)


def overlaps(a, b):
    return not (
        a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]
        or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]
    )


class LayoutTest(unittest.TestCase):
    def test_determinism(self):
        first = generate_layout(12345, SCREEN_W, SCREEN_H)
        second = generate_layout(12345, SCREEN_W, SCREEN_H)
        self.assertEqual(first, second)
        kwargs = dict(seed=99, screen_w=1920, screen_h=1080, per_size=2, margin=40, min_gap=20)
        self.assertEqual(generate_layout(**kwargs), generate_layout(**kwargs))

    def test_ids_and_sizes(self):
        layout = generate_layout(1, SCREEN_W, SCREEN_H)
        expected = [(f"s{size}_{index}", size) for size in SIZES for index in range(3)]
        self.assertEqual([(item["id"], item["size"]) for item in layout], expected)
        self.assertEqual(len(layout), 12)
        for item in layout:
            self.assertEqual(set(item.keys()), {"id", "size", "rect"})
            rect = item["rect"]
            self.assertIsInstance(rect, list)
            self.assertEqual(len(rect), 4)
            x, y, w, h = rect
            for value in (x, y, w, h):
                self.assertIsInstance(value, int)
            self.assertEqual((w, h), (item["size"], item["size"]))
            self.assertIn(item["size"], SIZES)

    def test_rects_inside_margins_no_overlap_and_min_gap_for_200_seeds(self):
        seen = set()
        for seed in range(200):
            layout = generate_layout(seed, SCREEN_W, SCREEN_H)
            self.assertEqual(len(layout), 12)
            rects = []
            for item in layout:
                x, y, w, h = item["rect"]
                self.assertGreaterEqual(x, MARGIN)
                self.assertGreaterEqual(y, MARGIN)
                self.assertLessEqual(x + w, SCREEN_W - MARGIN)
                self.assertLessEqual(y + h, SCREEN_H - MARGIN)
                self.assertEqual(w, item["size"])
                self.assertEqual(h, item["size"])
                rects.append(item["rect"])
            for i in range(len(rects)):
                for j in range(i + 1, len(rects)):
                    self.assertFalse(overlaps(rects[i], rects[j]))
                    self.assertGreaterEqual(edge_gap(rects[i], rects[j]), MIN_GAP)
            seen.add(tuple(tuple(item["rect"]) for item in layout))
        self.assertEqual(len(seen), 200)

    def test_different_seeds_give_different_layouts(self):
        self.assertNotEqual(
            generate_layout(0, SCREEN_W, SCREEN_H),
            generate_layout(1, SCREEN_W, SCREEN_H),
        )

    def test_impossible_screen_raises(self):
        for seed in (0, 1, 7):
            with self.assertRaises(ValueError):
                generate_layout(seed, 300, 300)
        with self.assertRaises(ValueError):
            generate_layout(1, 100, 100)

    def test_per_size_margin_and_gap_are_honoured(self):
        margin = 10
        min_gap = 8
        layout = generate_layout(3, 800, 600, per_size=1, margin=margin, min_gap=min_gap)
        self.assertEqual([item["id"] for item in layout], [f"s{size}_0" for size in SIZES])
        rects = [item["rect"] for item in layout]
        for x, y, w, h in rects:
            self.assertGreaterEqual(x, margin)
            self.assertGreaterEqual(y, margin)
            self.assertLessEqual(x + w, 800 - margin)
            self.assertLessEqual(y + h, 600 - margin)
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                self.assertGreaterEqual(edge_gap(rects[i], rects[j]), min_gap)

    def test_layout_module_does_not_import_gtk(self):
        import aimlayer.harness.layout as layout
        source = Path(layout.__file__).read_text(encoding="utf-8")
        self.assertNotIn("gi.repository", source)
        self.assertNotIn("import Gtk", source)

    def test_layout_only_cli_writes_twelve_targets(self):
        from aimlayer.harness.fixture_app import main

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "layout.json"
            log = Path(tmp) / "clicks.jsonl"
            rc = main([
                "--layout-seed", "7",
                "--screen", "2560x1440",
                "--layout-out", str(out),
                "--click-log", str(log),
                "--layout-only",
            ])
            self.assertEqual(rc, 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["seed"], 7)
            self.assertEqual(data["screen"], [SCREEN_W, SCREEN_H])
            self.assertEqual(data["scale"], 1)
            self.assertEqual(len(data["targets"]), 12)
            self.assertEqual(data["targets"], generate_layout(7, SCREEN_W, SCREEN_H))
            self.assertFalse(log.exists())

    def test_layout_only_requires_screen(self):
        from aimlayer.harness.fixture_app import main

        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = main([
                "--layout-seed", "1",
                "--layout-out", "/tmp/aimlayer-f1-unused-layout.json",
                "--click-log", "/tmp/aimlayer-f1-unused-clicks.jsonl",
                "--layout-only",
            ])
        self.assertEqual(rc, 2)
        self.assertIn("--screen", err.getvalue())

    def test_hit_testing_is_half_open(self):
        from aimlayer.harness.fixture_app import find_target

        targets = [{"id": "s12_0", "size": 12, "rect": [10, 20, 12, 12]}]
        self.assertEqual(find_target(targets, 10, 20), "s12_0")
        self.assertEqual(find_target(targets, 21.9, 31.9), "s12_0")
        self.assertIsNone(find_target(targets, 22, 20))
        self.assertIsNone(find_target(targets, 10, 32))
        self.assertIsNone(find_target(targets, 9.9, 20))

    def test_control_reset_clears_hits_and_appends_event(self):
        from aimlayer.harness.fixture_app import _apply_reset

        class Area:
            def __init__(self):
                self.draws = 0

            def queue_draw(self):
                self.draws += 1

        with tempfile.TemporaryDirectory() as tmp:
            control = Path(tmp) / "control"
            control.write_text("reset\n", encoding="utf-8")
            hit_ids = {"s12_0", "s32_1"}
            area = Area()
            lines = []

            def append_log(record):
                lines.append(record)

            _apply_reset(control, hit_ids, area, append_log)
            self.assertEqual(hit_ids, set())
            self.assertEqual(area.draws, 1)
            self.assertFalse(control.exists())
            self.assertEqual(set(lines[0].keys()), {"t", "event"})
            self.assertEqual(lines[0]["event"], "reset")
            self.assertIsInstance(lines[0]["t"], float)

            # A file that does not ask for a reset is left alone.
            control.write_text("wait\n", encoding="utf-8")
            hit_ids.add("s16_0")
            _apply_reset(control, hit_ids, area, append_log)
            self.assertEqual(hit_ids, {"s16_0"})
            self.assertTrue(control.is_file())
            self.assertEqual(len(lines), 1)

    def test_gap_helper_matches_edge_distance(self):
        self.assertEqual(edge_gap([0, 0, 10, 10], [70, 0, 10, 10]), 60)
        self.assertLess(edge_gap([0, 0, 10, 10], [5, 0, 10, 10]), 0)
        self.assertTrue(overlaps([0, 0, 10, 10], [5, 0, 10, 10]))
        self.assertFalse(overlaps([0, 0, 10, 10], [10, 0, 10, 10]))
        diagonal = edge_gap([0, 0, 10, 10], [70, 70, 10, 10])
        self.assertAlmostEqual(diagonal, math.hypot(60, 60))
