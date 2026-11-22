import csv
import json
import tempfile
import unittest
from pathlib import Path

from aimlayer.harness import hybrid_rig as H


def ev(t, **kw):
    return {"time": "2026-11-21T04:%s+00:00" % t, **kw}


def key(t, k):
    return ev(t, op="input", type="key", keys=k)


AUDIT = [
    ev("19:00", op="screenshot", width=1280),                       # before the session: ignored
    key("20:00", H.START),
    ev("20:05", op="input", type="focus_app", route="atspi", verified="atspi_state"),
    ev("20:06", op="input", type="a11y_observe", route="atspi", count=100),
    ev("20:07", op="input", type="a11y_act", route="atspi", verified="none"),
    ev("20:08", op="input", type="a11y_act", route="atspi", verified="atspi_state", enter="sent",
       after_enter="none"),
    ev("20:09", op="input", type="a11y_act", route="fallback", reason="not_found"),
    ev("20:10", op="screenshot", width=1280),
    ev("20:11", op="screenshot", width=200, region={"x": 1, "y": 1, "w": 200, "h": 100}),
    ev("20:12", op="input", type="click", button=0),
    ev("20:13", op="input", type="key", keys="escape"),
    ev("20:14", op="input", type="zoom", route="screenshot"),
    ev("20:15", op="input", type="click_in_zoom", route="screenshot", changed=True),
    ev("20:16", op="input", type="click_in_zoom", route="refused", reason="zoom_used"),
    ev("20:17", op="input", type="key", route="refused", reason="wrong_window"),
    ev("20:18", op="input", type="click", route="refused", reason="strict_clicks"),
    key("20:30", H.DONE),
    key("20:31", "183:1 183:0"),                                   # old start key still counts
    ev("20:32", op="find", matches=1),
    ev("20:33", op="input", type="a11y_act", route="atspi", verified="atspi_state"),
    key("20:40", H.FAIL),
]


class HybridRigTest(unittest.TestCase):
    def test_split_and_count(self):
        tasks = H.split_tasks(AUDIT, ["LX3", "TG1"])
        self.assertEqual([(t, c) for t, c, _ in tasks], [("LX3", "success"), ("TG1", "failed")])
        c = H.count(tasks[0][2])
        self.assertEqual((c["a11y_acts"], c["a11y_verified"], c["a11y_unverified"], c["a11y_fallbacks"]),
                         (4, 1, 2, 1))          # enter without verification counts as unverified
        self.assertEqual((c["observes"], c["mouse_clicks"], c["full_shots"], c["region_shots"],
                          c["keyboard_ops"]), (1, 2, 1, 2, 1))     # markers are not keyboard ops
        self.assertEqual((c["zooms"], c["zoom_clicks"], c["zoom_clicks_changed"], c["zoom_refused"]),
                         (1, 1, 1, 1))
        self.assertEqual((c["keys_refused"], c["raw_clicks_refused"]), (1, 1))
        self.assertEqual(H.count(tasks[1][2])["forbidden_ops"], ["find"])

    def test_pending_then_finalize_is_public_safe_and_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            audit = Path(d) / "audit.jsonl"
            audit.write_text("".join(json.dumps(r) + "\n" for r in AUDIT))
            recs = H.pending("c1", "2026-11-21T04:19:30+00:00", "2026-11-21T04:41:00+00:00",
                             ["LX3", "TG1"], audit=audit, root=d,
                             execs=[H._t(ev("19:50")), H._t(ev("20:35"))])
            self.assertEqual([r["audit"]["exec_calls"] for r in recs], [1, 1])
            self.assertEqual(recs[0]["duration_s"], 30.0)
            self.assertEqual(len((Path(d) / "c1" / "gateway-audit.jsonl").read_text().splitlines()), 20)
            (Path(d) / "c1" / "verdicts.json").write_text(json.dumps({
                "LX3": {"status": "completed", "report_overclaim": True, "note": "secret song list"},
                "TG1": {"status": "failed"}}))
            out = Path(d) / "out"
            self.assertEqual(H.finalize("c1", out, root=d), 2)
            self.assertEqual(H.finalize("c1", out, root=d), 0)
            text = (out / "task-results.csv").read_text()
            self.assertNotIn("secret", text)
            rows = {r["task_id"]: r for r in csv.DictReader(text.splitlines())}
            self.assertEqual(rows["LX3"]["session_method"], "hybrid")
            self.assertIn("report_overclaim=1", rows["LX3"]["notes"])
            self.assertIn("forbidden=find", rows["TG1"]["notes"])
            self.assertIn("exec_calls=1", rows["LX3"]["notes"])
            self.assertEqual((rows["TG1"]["claimed_success"], rows["TG1"]["false_success"]), ("0", "0"))
            self.assertEqual(rows["LX3"]["clicks"], "2")              # one raw click, one zoom click
            self.assertIn("zoom_clicks=1 refused=1", rows["LX3"]["notes"])


if __name__ == "__main__":
    unittest.main()


class TestSplitWithoutStart(unittest.TestCase):
    def test_claims_without_start_keys(self):
        from aimlayer.harness.hybrid_rig import split_tasks
        k = lambda keys: {"op": "input", "type": "key", "keys": keys}
        rows = [{"op": "screenshot"}, k("184:1 184:0"), {"op": "input", "type": "do"}, k("185:1 185:0")]
        out = split_tasks(rows, ["T1", "T2"])
        self.assertEqual([(t, c, len(r)) for t, c, r in out], [("T1", "success", 2), ("T2", "failed", 2)])
