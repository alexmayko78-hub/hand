import json
import os
import tempfile
import unittest

from aimlayer.cleanup import (diff_states, log_mistake, plan_cleanup, residue, run_cleanup,
                              snapshot_state)


def state(windows, front=None, popups=None, tabs=None, apps=None):
    apps = apps if apps is not None else sorted({(w[0], w[1]) for w in windows})
    return {"apps": [list(a) for a in apps], "windows": [list(w) for w in windows], "front": front,
            "popups": popups or {}, "tabs": tabs or {}}


TG = ["telegram", 100, "frame", "Telegram"]
CH = ["google-chrome", 200, "frame", "News - Google Chrome"]
ED = ["gnome-text-editor", 300, "frame", "bash.md"]
BEFORE = state([TG, CH, ED], front=["telegram", 100, "Telegram"])


class TestPlan(unittest.TestCase):
    def test_nothing_changed(self):
        self.assertEqual(plan_cleanup(BEFORE, BEFORE, "telegram"), [])

    def test_expected_change_is_not_undone(self):
        after = state([TG, CH, ED, ["telegram", 100, "dialog", "Choose Files"]],
                      front=["telegram", 100, "Choose Files"])
        self.assertEqual(plan_cleanup(BEFORE, after, "telegram", expect_met=True), [])

    def test_a_existing_window_raised(self):
        after = state([TG, CH, ED], front=["google-chrome", 200, "News - Google Chrome"])
        self.assertEqual([s["op"] for s in plan_cleanup(BEFORE, after, "telegram")], ["refocus"])

    def test_b_new_dialog_then_refocus(self):
        after = state([TG, CH, ED, ["telegram", 100, "dialog", "Choose Files"]],
                      front=["telegram", 100, "Choose Files"])
        steps = plan_cleanup(BEFORE, after, "telegram")
        self.assertEqual([s["op"] for s in steps], ["close_new_window", "refocus"])
        self.assertEqual(steps[0]["window"], "100|Choose Files")

    def test_b_menu_in_front_window(self):
        after = state([TG, CH, ED], front=["telegram", 100, "Telegram"], popups={"100|Telegram": ["Copy"]})
        self.assertEqual([s["op"] for s in plan_cleanup(BEFORE, after, "telegram")], ["esc", "refocus"])

    def test_menu_of_a_new_window_is_not_escaped_separately(self):
        nw = ["telegram", 100, "dialog", "Settings"]
        after = state([TG, CH, ED, nw], front=["telegram", 100, "Settings"], popups={"100|Settings": ["X"]})
        self.assertEqual([s["op"] for s in plan_cleanup(BEFORE, after, "telegram")],
                         ["close_new_window", "refocus"])

    def test_c_new_process(self):
        after = state([TG, CH, ED, ["gnome-calculator", 400, "frame", "Calculator"]],
                      front=["gnome-calculator", 400, "Calculator"])
        steps = plan_cleanup(BEFORE, after, "telegram")
        self.assertEqual(steps[0], {"op": "end_process", "app": "gnome-calculator", "pid": 400})
        self.assertEqual(steps[-1]["op"], "refocus")

    def test_windowless_app_opening_a_window_is_not_ended(self):
        before = state([TG], front=["telegram", 100, "Telegram"], apps=[("telegram", 100), ("tray", 500)])
        after = state([TG, ["tray", 500, "frame", "Tray"]], front=["tray", 500, "Tray"],
                      apps=[("telegram", 100), ("tray", 500)])
        self.assertEqual([s["op"] for s in plan_cleanup(before, after, "telegram")],
                         ["close_new_window", "refocus"])

    def test_d_new_tab(self):
        before = state([TG, CH], front=["telegram", 100, "Telegram"],
                       tabs={"200|News - Google Chrome": {"tabs": ["News"], "selected": "News"}})
        ch2 = ["google-chrome", 200, "frame", "Ad - Google Chrome"]
        after = state([TG, ch2], front=["google-chrome", 200, "Ad - Google Chrome"],
                      tabs={"200|Ad - Google Chrome": {"tabs": ["News", "Ad"], "selected": "Ad"}})
        steps = plan_cleanup(before, after, "telegram")
        self.assertEqual(steps[0], {"op": "close_tab", "window": "200|Ad - Google Chrome", "tab": "Ad"})
        self.assertEqual(steps[1]["op"], "refocus")

    def test_d_page_changed(self):
        before = state([TG, CH], front=["telegram", 100, "Telegram"],
                       tabs={"200|News - Google Chrome": {"tabs": ["News"], "selected": "News"}})
        ch2 = ["google-chrome", 200, "frame", "Ad - Google Chrome"]
        after = state([TG, ch2], front=["google-chrome", 200, "Ad - Google Chrome"],
                      tabs={"200|Ad - Google Chrome": {"tabs": ["Ad"], "selected": "Ad"}})
        self.assertEqual(plan_cleanup(before, after, "telegram")[0]["op"], "back")

    def test_d_unreadable_tabs_is_incomplete_not_a_guess(self):
        ch2 = ["google-chrome", 200, "frame", "Ad - Google Chrome"]
        after = state([TG, ch2, ED], front=["google-chrome", 200, "Ad - Google Chrome"])
        steps = plan_cleanup(BEFORE, after, "telegram")
        # no Ctrl+W or Back on a tab it cannot see; bringing the target back is still safe
        self.assertEqual([s["op"] for s in steps], ["incomplete", "refocus"])
        self.assertIn("not readable", steps[0]["why"])

    def test_title_change_outside_browser_is_incomplete(self):
        ed2 = ["gnome-text-editor", 300, "frame", "*bash.md"]
        after = state([TG, CH, ed2], front=["telegram", 100, "Telegram"])
        self.assertEqual([s["op"] for s in plan_cleanup(BEFORE, after, "telegram")], ["incomplete"])

    def test_closed_window_is_incomplete(self):
        after = state([TG, CH], front=["telegram", 100, "Telegram"], apps=[("telegram", 100),
                      ("google-chrome", 200), ("gnome-text-editor", 300)])
        steps = plan_cleanup(BEFORE, after, "telegram")
        self.assertEqual([s["op"] for s in steps], ["incomplete"])
        self.assertIn("window closed", steps[0]["why"])

    def test_never_plans_actions_on_preexisting_windows(self):
        """Every acting step names something that did not exist before, or is refocus/back/close_tab."""
        after = state([TG, CH, ED, ["telegram", 100, "dialog", "D"], ["x", 9, "frame", "X"]],
                      front=["x", 9, "X"], popups={"100|Telegram": ["m"]})
        before_keys = {"%s|%s" % (w[1], w[3]) for w in BEFORE["windows"]}
        for s in plan_cleanup(BEFORE, after, "telegram"):
            if s["op"] == "close_new_window":
                self.assertNotIn(s["window"], before_keys)
            if s["op"] == "end_process":
                self.assertNotIn(s["pid"], {a[1] for a in BEFORE["apps"]})


class TestRun(unittest.TestCase):
    def test_done_when_state_restored(self):
        after = state([TG, CH, ED, ["telegram", 100, "dialog", "Choose Files"]],
                      front=["telegram", 100, "Choose Files"])
        steps = plan_cleanup(BEFORE, after, "telegram")
        calls = []
        ops = {"close_new_window": lambda s: (calls.append(s["op"]) or True, "esc"),
               "refocus": lambda s: (calls.append(s["op"]) or True, "ok")}
        r = run_cleanup(steps, ops, lambda: BEFORE, BEFORE, "telegram")
        self.assertEqual(r["cleanup"], "done")
        self.assertEqual(calls, ["close_new_window", "refocus"])

    def test_incomplete_when_something_is_left(self):
        nw = ["telegram", 100, "dialog", "Choose Files"]
        after = state([TG, CH, ED, nw], front=["telegram", 100, "Choose Files"])
        steps = plan_cleanup(BEFORE, after, "telegram")
        ops = {"close_new_window": lambda s: (False, "still open"), "refocus": lambda s: (True, "")}
        r = run_cleanup(steps, ops, lambda: after, BEFORE, "telegram")
        self.assertEqual(r["cleanup"], "incomplete")
        self.assertTrue(r["left"])
        self.assertIn("close_new_window failed: still open", r["incomplete"])

    def test_handler_error_is_reported(self):
        steps = [{"op": "refocus", "app": "telegram"}]
        r = run_cleanup(steps, {"refocus": lambda s: 1 / 0}, lambda: BEFORE, BEFORE, "telegram")
        self.assertEqual(r["cleanup"], "incomplete")
        self.assertIn("error", r["steps"][0]["detail"])

    def test_no_steps(self):
        self.assertEqual(run_cleanup([], {}, lambda: BEFORE, BEFORE, "telegram")["cleanup"], "none")

    def test_residue_front(self):
        now = state([TG, CH, ED], front=["google-chrome", 200, "News - Google Chrome"])
        self.assertEqual(residue(BEFORE, now, "telegram"), ["front: google-chrome"])


class Node:
    def __init__(self, name, role, states=("showing",), children=(), pid=0):
        self.name, self.role, self.states, self.children, self.pid = name, role, set(states), list(children), pid


class Be:
    def __init__(self, apps):
        self._apps = apps

    def apps(self):
        return self._apps

    def name(self, h):
        return h.name

    def role(self, h):
        return h.role

    def states(self, h):
        return frozenset(h.states)

    def children(self, h):
        return h.children

    def pid(self, h):
        return h.pid


class TestSnapshot(unittest.TestCase):
    def test_snapshot(self):
        menu = Node("Copy", "menu")
        hidden = Node("Hidden", "menu", states=())
        tg = Node("telegram", "application", children=[
            Node("Telegram", "frame", states=("showing", "active"), children=[menu, hidden])], pid=100)
        tabs = Node("", "page tab list", children=[Node("News", "page tab", states=("showing", "selected")),
                                                   Node("Mail", "page tab")])
        page = Node("", "document web", children=[Node("deep", "page tab")])
        ch = Node("google-chrome", "application", children=[
            Node("News - Google Chrome", "frame", children=[tabs, page])], pid=200)
        tray = Node("tray", "application", pid=500)
        shell = Node("gnome-shell", "application", pid=1)
        s = snapshot_state(Be([shell, tg, ch, tray]))
        self.assertEqual(s["front"], ["telegram", 100, "Telegram"])
        self.assertIn(["tray", 500], s["apps"])
        self.assertNotIn(["gnome-shell", 1], s["apps"])
        self.assertEqual(s["popups"], {"100|Telegram": ["Copy"]})
        self.assertEqual(s["tabs"], {"200|News - Google Chrome": {"tabs": ["News", "Mail"], "selected": "News"}})
        self.assertEqual(diff_states(s, s)["new_windows"], [])


class TestLog(unittest.TestCase):
    def test_log_mistake(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "sub", "m.jsonl")
            log_mistake({"app": "telegram", "cleanup": "done"}, p)
            row = json.loads(open(p).read())
            self.assertEqual(row["cleanup"], "done")
            self.assertIn("time", row)


if __name__ == "__main__":
    unittest.main()
