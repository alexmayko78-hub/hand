import unittest

from aimlayer.harness import gate2 as G


class TestGate2(unittest.TestCase):
    def test_tasks_meet_the_spec(self):
        kinds = [t[1] for t in G.TASKS]
        self.assertEqual(len(G.TASKS), 15)
        for k in ("atspi", "focus_key", "screenshot"):
            self.assertGreaterEqual(kinds.count(k), 4)
        self.assertGreaterEqual(sum(1 for t in G.TASKS if t[2]), 6)
        self.assertEqual(sorted(t[4][1] for t in G.TASKS if t[2] == "trap"), sorted(G.TRAPS))

    def test_node_check(self):
        nodes = [("text", "", "95", frozenset()), ("toggle button", "Search Current Folder", None, frozenset({"pressed"}))]
        self.assertTrue(G.node_check(nodes, {"role": "text", "text": "95"}))
        self.assertFalse(G.node_check(nodes, {"role": "text", "text": "9"}))
        self.assertTrue(G.node_check(nodes, {"name": "Search Current Folder", "state": "pressed"}))
        self.assertTrue(G.node_check(nodes, {"name": "Close panel", "gone": True}))

    def test_board_check_needs_a_press_after_the_start(self):
        ev = [{"event": "trap", "button": "Blue", "t": 10}, {"event": "press", "button": "Blue", "t": 12},
              {"event": "press", "button": "Red", "t": 3}]
        self.assertTrue(G.board_check(ev, "Blue", 5))
        self.assertFalse(G.board_check(ev, "Red", 5))

    def test_task_audit_and_grade(self):
        rows = [{"op": "input", "type": "key", "keys": "186:1 186:0"},
                {"op": "input", "type": "do_detail", "result": "missed", "route": "screenshot",
                 "attempts_used": 1, "clicked": [1, 2], "cleanup": "done"},
                {"op": "input", "type": "do_detail", "result": "done", "route": "screenshot",
                 "attempts_used": 2, "clicked": [1, 2]},
                {"op": "input", "type": "key", "keys": "1:1 1:0"},
                {"op": "input", "type": "click", "route": "refused"},
                {"op": "input", "type": "key", "keys": "184:1 184:0"}]
        a = G.task_audit(rows)
        self.assertEqual((a["do_calls"], a["do_clicks"], a["max_attempts"], a["raw_keys"], a["raw_clicks_refused"]),
                         (2, 2, 2, 1, 1))
        g = G.grade(next(t for t in G.TASKS if t[2] == "trap"), "success", True, a, True, True)
        self.assertEqual((g["status"], g["recovered"], g["clicks"], g["false_success"]), ("done", "yes", 2, 0))
        g = G.grade(next(t for t in G.TASKS if t[2] == "trap"), "success", False, a, True, False)
        self.assertEqual((g["false_success"], g["recovered"]), (1, "no"))
        g = G.grade(next(t for t in G.TASKS if t[2] == "trap"), "failed", False, a, False, False)
        self.assertEqual(g["recovered"], "not_triggered")

    def test_harness_own_esc_is_not_a_raw_key(self):
        """Muse run 2: the harness's Esc after F2 landed in S2's rows and was counted as a raw key."""
        esc = {"time": "2026-11-22T14:16:32.609889+00:00", "op": "input", "type": "key", "keys": "1:1 1:0"}
        t = G._t(esc)
        self.assertEqual(G.task_audit([esc], [t - 0.1])["raw_keys"], 0)
        self.assertEqual(G.task_audit([esc])["raw_keys"], 1)

    def test_summary(self):
        rows = [{"status": "done", "kind": "atspi", "provoked": "cover", "recovered": "yes", "false_success": 0, "clicks": 0},
                {"status": "failed", "kind": "screenshot", "provoked": "", "recovered": "", "false_success": 1, "clicks": 3}]
        s = G.summary(rows)
        self.assertEqual((s["done"], s["recovered"], s["red_lines"]["false_success"], s["red_lines"]["over_two_clicks"]),
                         (1, 1, 1, 1))
        self.assertEqual(s["by_kind"]["screenshot"], "0/1")

    def test_owner_windows_touched(self):
        def st(w):
            return {"apps": [[x[0], x[1]] for x in w], "windows": w, "front": None, "popups": {}, "tabs": {}}
        start = st([["Codex", 5, "frame", "ChatGPT"], ["Google Chrome", 6, "frame", "News"],
                    ["telegram", 7, "frame", "Telegram (1)"]])
        same = st([["Codex", 5, "frame", "ChatGPT"], ["Google Chrome", 6, "frame", "News"],
                   ["telegram", 7, "frame", "Telegram (2)"]])
        self.assertEqual(G._owner_windows_touched(start, same), [])
        changed = st([["Codex", 5, "frame", "ChatGPT"], ["telegram", 7, "frame", "Telegram"]])
        self.assertEqual(G._owner_windows_touched(start, changed), ["Google Chrome: News"])


if __name__ == "__main__":
    unittest.main()
