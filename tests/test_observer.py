import unittest

from aimlayer.harness import observer as O
from aimlayer.harness import muse_rig as R


def key(t, keys):
    return {"epoch": t, "op": "input", "type": "key", "keys": keys}


def click(t):
    return {"epoch": t, "op": "input", "type": "click"}


def move(t, x, y):
    return {"epoch": t, "op": "input", "type": "move", "x": x, "y": y}


class ObserverTest(unittest.TestCase):
    def test_marker_parsing_names_and_codes(self):
        self.assertEqual(O.marker_of(key(1, "f2")), "f2")
        self.assertEqual(O.marker_of(key(1, "F4")), "f4")
        self.assertEqual(O.marker_of(key(1, "60:1 60:0")), "f2")
        self.assertEqual(O.marker_of(key(1, "62:1 62:0")), "f4")
        self.assertEqual(O.marker_of(key(1, "66:1 66:0")), "f8")
        self.assertIsNone(O.marker_of(key(1, "125:1 125:0")))          # super is not a marker
        self.assertIsNone(O.marker_of(key(1, "29:1 38:1 38:0 29:0")))  # ctrl+l is not a marker
        self.assertIsNone(O.marker_of(click(1)))

    def test_new_markers_f13_f14_f15_by_raw_code(self):
        self.assertEqual(O.marker_of(key(1, "183:1 183:0")), "f2")
        self.assertEqual(O.marker_of(key(1, "184:1 184:0")), "f4")
        self.assertEqual(O.marker_of(key(1, "185:1 185:0")), "f8")

    def test_segments_and_claims(self):
        rows = [click(0.5),                              # before the first task: ignored
                key(1, "f2"), move(2, 100, 100), click(3), {"epoch": 4, "op": "screenshot", "region": {"x": 1}}, click(5), key(6, "f4"),
                key(7, "60:1 60:0"), click(8), key(9, "66:1 66:0"),
                key(10, "f2"), click(11)]                # unfinished
        segs = O.segment(rows)
        self.assertEqual([s["claim"] for s in segs], ["success", "failed", None])
        self.assertEqual(sum(1 for d in segs[0]["rows"] if R.is_click(d)), 2)
        self.assertEqual(sum(1 for d in segs[1]["rows"] if R.is_click(d)), 1)
        self.assertIsNone(segs[2]["end"])

    def test_second_start_closes_the_earlier_task_unfinished(self):
        segs = O.segment([key(1, "f2"), click(2), key(3, "f2"), click(4), key(5, "f4")])
        self.assertEqual(len(segs), 2)
        self.assertIsNone(segs[0]["claim"])
        self.assertEqual(segs[1]["claim"], "success")

    def test_marker_keys_do_not_count_as_typing(self):
        segs = O.segment([key(1, "f2"), click(2), key(3, "f4")])
        a = O.summarise(segs[0])
        self.assertEqual((a["target_clicks"], a["keyboard_ops"]), (1, 0))

    def test_real_clicks_near_the_bottom_centre_are_counted(self):
        segs = O.segment([key(1, "f2"), move(2, 1122, 1344), click(3), key(4, "f4")])
        self.assertEqual(O.summarise(segs[0])["target_clicks"], 1)       # no DONE buttons in this mode

    def test_typing_and_forbidden_ops_are_reported(self):
        rows = [key(1, "f2"), {"epoch": 2, "op": "input", "type": "type", "text_len": 2}, key(3, "ctrl+l"),
                {"epoch": 4, "op": "find"}, key(5, "f8")]
        a = O.summarise(O.segment(rows)[0])
        self.assertEqual(a["keyboard_ops"], 2)
        self.assertEqual(a["forbidden_ops"], ["find"])


if __name__ == "__main__":
    unittest.main()
