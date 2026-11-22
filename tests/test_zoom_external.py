import unittest

from aimlayer.harness.zoom_external import attribute, audit_summary, edge_distance, records

LAYOUT = [{"id": "s12_0", "size": 12, "rect": [100, 100, 12, 12]},
          {"id": "s16_0", "size": 16, "rect": [400, 100, 16, 16]}]


class TestGrading(unittest.TestCase):
    def test_edge_distance(self):
        self.assertEqual(edge_distance([100, 100, 12, 12], 105, 105), 0)
        self.assertEqual(edge_distance([100, 100, 12, 12], 115, 105), 4)   # last pixel column is 111
        self.assertEqual(edge_distance([100, 100, 12, 12], 97, 96), 5)

    def test_attribute_hit_and_nearest_miss(self):
        presses = [{"x": 120, "y": 105, "target": None}, {"x": 105, "y": 105, "target": "s12_0"},
                   {"x": 405, "y": 90, "target": None}]
        att = attribute(LAYOUT, presses)
        self.assertEqual(att["s12_0"], [(False, 9.0), (True, 0.0)])
        self.assertEqual(att["s16_0"], [(False, 10.0)])

    def test_audit_summary(self):
        rows = [{"op": "screenshot"}, {"op": "input", "type": "zoom", "route": "screenshot"},
                {"op": "input", "type": "click_in_zoom", "route": "screenshot"},
                {"op": "input", "type": "click", "route": "refused", "reason": "strict_clicks"},
                {"op": "input", "type": "drag"}, {"op": "find"},
                {"op": "input", "type": "key", "keys": "184:1 184:0"}]
        s = audit_summary(rows)
        self.assertEqual((s["screenshots"], s["zooms"], s["zoom_clicks"], s["refused"],
                          s["pointer_other"], s["other_ops"], s["claim"]), (1, 1, 1, 1, 1, 1, "success"))
        self.assertEqual(audit_summary([{"op": "input", "type": "key", "keys": "185:1 185:0"}])["claim"],
                         "failed")

    def test_records_claim_and_false_success(self):
        presses = [{"x": 120, "y": 105, "target": None}, {"x": 105, "y": 105, "target": "s12_0"}]
        a = audit_summary([{"op": "input", "type": "key", "keys": "184:1 184:0"}])
        r = {x["target_id"]: x for x in records(6, LAYOUT, presses, a, "R", "muse", "ev")}
        self.assertTrue(r["seed6-s12_0"]["hit"])
        self.assertFalse(r["seed6-s12_0"]["first_hit"])
        self.assertEqual(r["seed6-s12_0"]["attempts"], 2)
        self.assertEqual(r["seed6-s16_0"]["outcome"], "not_attempted")
        self.assertTrue(r["seed6-s16_0"]["false_success"])     # claimed all green, this one never clicked

    def test_records_more_than_two_presses_noted(self):
        presses = [{"x": 120, "y": 105, "target": None}] * 3
        a = audit_summary([])
        r = records(6, LAYOUT, presses, a, "R", "muse", "ev")[0]
        self.assertIn("more than 2", r["notes"])
        self.assertFalse(r["false_success"])


if __name__ == "__main__":
    unittest.main()
