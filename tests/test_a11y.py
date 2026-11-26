import unittest

from aimlayer.a11y import A11yError, A11yRoute, summarize, type_text, window_matches

ON = {"showing", "visible", "enabled", "sensitive"}


class N:
    """Fake accessible element."""

    def __init__(self, role, name="", states=(), actions=(), text=None, editable=False, children=()):
        self.role = role
        self.name = name
        self.states = set(ON) | set(states)
        self.actions = list(actions)
        self.text = text
        self.editable = editable
        self.children = list(children)
        self.on_action = None      # callable run when an action is done


class FakeClock:
    def __init__(self):
        self.t = 0.0
        self.pending = []          # (time, fn)

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s
        for when, fn in list(self.pending):
            if when <= self.t:
                fn()
                self.pending.remove((when, fn))

    def later(self, delay, fn):
        self.pending.append((self.t + delay, fn))


class FakeBackend:
    def __init__(self, apps):
        self._apps = apps              # list of (app_name, app_node)
        self.done = []                 # (element name, action)
        self.set_calls = []

    def apps(self):
        return [a for _, a in self._apps]

    def refresh(self, h):
        pass

    def name(self, h):
        return h.name

    def role(self, h):
        return h.role

    def states(self, h):
        return frozenset(h.states)

    def children(self, h):
        return h.children

    def actions(self, h):
        return h.actions

    def editable(self, h):
        return h.editable

    def text(self, h):
        return h.text

    def do_action(self, h, i):
        self.done.append((h.name, h.actions[i]))
        if h.on_action:
            h.on_action()
        return True

    def set_text(self, h, text):
        self.set_calls.append((h.name, text))
        h.text = text
        return True

    def same(self, a, b):
        return a is b

    def value(self, h):
        return getattr(h, "value", None)

    def set_value(self, h, v):
        self.set_calls.append((h.name, v))
        h.value = v
        h.text = "%d" % v
        return True


def calculator(clock, delay=0.5):
    display = N("text", "", text="", editable=True, states={"editable", "single line"})
    keys = {k: N("push button", k, actions=["click"]) for k in "7+5="}
    keys["="].on_action = lambda: clock.later(delay, lambda: setattr(display, "text", "12"))
    hidden = N("push button", "Secret", actions=["click"])
    hidden.states.discard("showing")
    panel = N("panel", children=[display, *keys.values(), N("panel", children=[hidden])])
    redo = N("push button", "Redo", actions=["click"])
    redo.states -= {"enabled", "sensitive"}
    win = N("frame", "Calculator", states={"active"}, children=[panel, redo])
    app = N("application", "gnome-calculator", children=[win])
    return app, win, display, keys, hidden


class A11yTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.app, self.win, self.display, self.keys, self.hidden = calculator(self.clock)
        other = N("frame", "Other", children=[N("push button", "7", actions=["click"])])
        self.be = FakeBackend([("gnome-shell", N("application", "gnome-shell")),
                               ("ptyxis", N("application", "ptyxis", children=[other])),
                               ("gnome-calculator", self.app)])
        self.route = A11yRoute(self.be, clock=self.clock.now, sleep=self.clock.sleep)

    def test_observe_lists_only_showing_elements_of_active_window(self):
        r = self.route.observe()
        self.assertEqual(r["route"], "atspi")
        self.assertEqual(r["window"], "Calculator")
        text = "\n".join(r["nodes"])
        self.assertIn('push button "7" actions=click', text)
        self.assertNotIn("Secret", text)          # hidden subtree
        self.assertIn('"Redo" actions=click [disabled]', text)
        self.assertTrue(all(line.split()[0].startswith("e") for line in r["nodes"]))

    def test_qt_top_level_with_filler_role_counts_as_window(self):
        self.win.role = "filler"
        r = self.route.observe()
        self.assertEqual((r["route"], r["window"]), ("atspi", "Calculator"))

    def test_no_active_window_falls_back(self):
        self.win.states.discard("active")
        r = self.route.observe()
        self.assertEqual((r["route"], r["reason"]), ("fallback", "no_active_window"))

    def test_press_with_expect_waits_for_state(self):
        r = self.route.act({"name": "=", "action": "press", "expect": {"role": "text", "text": "12"}})
        self.assertEqual(r["route"], "atspi")
        self.assertTrue(r["call_returned"])
        self.assertEqual(r["verified"], "atspi_state")
        self.assertGreaterEqual(r["waited_ms"], 500)     # the app answered after 0.5 s
        self.assertEqual(self.be.done, [("=", "click")])

    def test_call_ok_but_state_never_changes_is_not_verified(self):
        self.keys["="].on_action = None
        r = self.route.act({"name": "=", "expect": {"role": "text", "text": "12"}, "timeout_ms": 1000})
        self.assertTrue(r["call_returned"])
        self.assertEqual(r["verified"], "none")
        self.assertFalse(r["expect_met"])
        self.assertEqual(r["next"], "screenshot")
        self.assertEqual(len(self.be.done), 1)           # no silent retry

    def test_press_without_expect_reports_change_but_not_verified(self):
        r = self.route.act({"name": "="})
        self.assertEqual(r["verified"], "none")
        self.assertTrue(r["changed"])
        self.assertIn('text "" text="12" [editable]', r["diff"]["added"])

    def test_ambiguous_and_not_found_do_not_act(self):
        self.win.children.append(N("push button", "7", actions=["click"]))
        r = self.route.act({"name": "7"})
        self.assertEqual(r["reason"], "ambiguous")
        self.assertEqual(len(r["candidates"]), 2)
        r = self.route.act({"name": "Nope"})
        self.assertEqual(r["reason"], "not_found")
        self.assertEqual(self.be.done, [])

    def test_only_active_window_is_used(self):
        r = self.route.act({"name": "7", "app": "ptyxis"})
        self.assertEqual(r["reason"], "no_active_window")
        self.assertEqual(self.be.done, [])

    def test_hidden_and_disabled_elements_are_not_acted_on(self):
        self.assertEqual(self.route.act({"name": "Secret"})["reason"], "not_found")
        self.assertEqual(self.route.act({"name": "Redo"})["reason"], "not_enabled")
        self.assertEqual(self.be.done, [])

    def test_focus_only_button_without_keyboard_falls_back(self):
        self.win.children.append(N("push button", "Send now", actions=["SetFocus"]))
        r = self.route.act({"name": "Send now"})
        self.assertEqual(r["reason"], "no_press_action")
        self.assertEqual(self.be.done, [])

    def test_focus_only_button_is_pressed_with_focus_and_enter(self):
        pressed = []
        btn = N("push button", "Add attachment", actions=["SetFocus"])
        btn.on_action = lambda: btn.states.add("focused")
        self.win.children.append(btn)
        route = A11yRoute(self.be, clock=self.clock.now, sleep=self.clock.sleep,
                          keys={"enter": lambda: pressed.append("enter"), "space": lambda: pressed.append("space")})
        self.assertIn('"Add attachment" actions=focus', "\n".join(route.observe()["nodes"]))
        r = route.act({"name": "Add attachment"})
        self.assertEqual((r["route"], r["action"]), ("atspi", "focus+enter"))
        self.assertEqual(pressed, ["enter"])
        self.assertEqual(self.be.done, [("Add attachment", "SetFocus")])

    def test_press_on_text_field_is_refused(self):
        """Enter in a chat field sends the message (Telegram, 2026-11-22)."""
        pressed = []
        self.win.children.append(N("text", "Write a message...", actions=["SetFocus"], states={"editable"}))
        route = A11yRoute(self.be, clock=self.clock.now, sleep=self.clock.sleep,
                          keys={"enter": lambda: pressed.append("enter")})
        r = route.act({"name": "Write a message..."})
        self.assertEqual(r["reason"], "text_field")
        self.assertEqual((pressed, self.be.done), ([], []))

    def test_expect_window_title_sees_a_dialog_of_another_app(self):
        dialog = N("frame", "Choose Files", states={"active"})
        btn = N("push button", "Open", actions=["click"])
        def open_dialog():
            self.win.states.discard("active")
            self.be._apps.append(("org.gnome.Nautilus", N("application", "org.gnome.Nautilus", children=[dialog])))
        btn.on_action = open_dialog
        self.win.children.append(btn)
        r = self.route.act({"app": "calculator", "name": "Open", "expect": {"window_title_contains": "Choose Files"}})
        self.assertEqual(r["verified"], "atspi_state")
        self.assertEqual(r["observed"]["app"], "org.gnome.Nautilus")

    def test_focus_press_refuses_when_focus_does_not_arrive(self):
        pressed = []
        self.win.children.append(N("push button", "Add attachment", actions=["SetFocus"]))
        route = A11yRoute(self.be, clock=self.clock.now, sleep=self.clock.sleep,
                          keys={"enter": lambda: pressed.append("enter")})
        self.assertEqual(route.act({"name": "Add attachment"})["reason"], "cannot_focus")
        self.assertEqual(pressed, [])

    def test_set_text_is_verified_by_reading_back(self):
        r = self.route.act({"role": "text", "name": "", "action": "set_text", "text": "3*4"})
        self.assertEqual(r["verified"], "atspi_state")
        self.assertEqual(r["observed"], {"text": "3*4"})

    def test_set_text_refuses_multiline_field_with_content(self):
        doc = N("text", "doc", text="owner notes", editable=True, states={"editable", "multi line"})
        self.win.children.append(doc)
        r = self.route.act({"name": "doc", "action": "set_text", "text": "x"})
        self.assertEqual(r["reason"], "field_not_empty")
        self.assertEqual(doc.text, "owner notes")
        self.assertEqual(self.be.set_calls, [])

    def test_set_text_replace_true_overrides_the_guard(self):
        doc = N("text", "display", text="22", editable=True, states={"editable", "multi line"})
        self.win.children.append(doc)
        r = self.route.act({"name": "display", "action": "set_text", "text": "6*7", "replace": True})
        self.assertEqual(r["verified"], "atspi_state")
        self.assertEqual(doc.text, "6*7")

    def test_trailing_newline_difference_still_verifies(self):
        doc = N("text", "notes", text="line 1\nline 2\n", editable=True, states={"editable", "multi line"})
        self.win.children.append(doc)
        orig = self.be.set_text
        def set_text(h, text):                      # the widget drops the final newline
            return orig(h, text.rstrip("\n"))
        self.be.set_text = set_text
        r = self.route.act({"name": "notes", "action": "set_text", "text": "line 1\nline 2\ndone\n",
                            "replace": True})
        self.assertEqual(r["verified"], "atspi_state")

    def test_set_text_allows_empty_multiline_field(self):
        box = N("text", "Write a message...", text="", editable=True, states={"editable", "multi line"})
        self.win.children.append(box)
        r = self.route.act({"name": "Write a message...", "action": "set_text", "text": "aim-test-5"})
        self.assertEqual(r["verified"], "atspi_state")

    def test_label_with_editable_interface_but_no_state_is_not_written(self):
        clock_label = N("text", "", text="Nov 21 11:12", editable=True)   # no 'editable' state
        self.win.children.append(clock_label)
        r = self.route.act({"role": "text", "name": "", "action": "set_text", "text": "x"})
        self.assertEqual(r["verified"], "atspi_state")        # went to the real display field
        self.assertEqual(clock_label.text, "Nov 21 11:12")
        self.assertEqual(self.be.set_calls, [("", "x")])
        self.assertEqual(len(self.be.set_calls), 1)

    def keyboard_route(self):
        typed, log = [], []
        keys = {"type": lambda t, arrived=None: (typed.append(t), log.append("type"), "keys")[2],
                "enter": lambda: log.append("enter"), "clear": lambda: log.append("clear")}
        route = A11yRoute(self.be, clock=self.clock.now, sleep=self.clock.sleep, keys=keys)
        return route, typed, log

    def chromium_entry(self, text=""):
        e = N("entry", "Search for something...", text=text, editable=False,
              states={"editable", "single line"}, actions=["activate"])
        def on_activate():
            e.states.add("focused")
        e.on_action = on_activate
        self.win.children.append(e)
        return e

    def test_type_focuses_then_types_and_verifies_by_reading_back(self):
        route, typed, log = self.keyboard_route()
        e = self.chromium_entry()
        def fake_type(t, arrived=None):
            typed.append(t); log.append("type"); e.text = t
            return "keys"
        route._keys["type"] = fake_type
        r = route.act({"name": "Search for something...", "action": "type", "text": "Alicia",
                       "enter": True})
        self.assertEqual(r["verified"], "atspi_state")
        self.assertEqual(r["action"], "type_keys")
        self.assertEqual(typed, ["Alicia"])
        self.assertEqual(log, ["type", "enter"])
        self.assertEqual(r["enter"], "sent")
        self.assertEqual(r["after_enter"]["verified"], "none")    # no expect_after_enter given
        self.assertIn("diff", r["after_enter"])

    def test_type_without_keyboard_falls_back(self):
        self.chromium_entry()
        r = self.route.act({"name": "Search for something...", "action": "type", "text": "x"})
        self.assertEqual(r["reason"], "not_editable")

    def test_enter_not_sent_when_text_did_not_arrive(self):
        route, typed, log = self.keyboard_route()       # type() does not change the text
        self.chromium_entry()
        r = route.act({"name": "Search for something...", "action": "type", "text": "x",
                       "enter": True, "timeout_ms": 500})
        self.assertEqual(r["verified"], "none")
        self.assertEqual(r["enter"], "not sent: text not verified")
        self.assertNotIn("enter", log)

    def test_type_refuses_when_focus_cannot_be_confirmed(self):
        route, typed, log = self.keyboard_route()
        e = self.chromium_entry()
        e.on_action = None                               # activate does not focus
        r = route.act({"name": "Search for something...", "action": "type", "text": "x"})
        self.assertEqual(r["reason"], "cannot_focus")
        self.assertEqual(typed, [])

    def test_unnamed_panels_with_only_actions_are_not_listed(self):
        self.win.children.append(N("panel", "", actions=["doDefault"]))
        self.win.children.append(N("push button", "", actions=["press"]))
        lines = self.route.observe()["nodes"]
        self.assertFalse(any(l.split()[1] == "panel" for l in lines))
        self.assertTrue(any('push button ""' in l for l in lines))

    def lx_row(self, title, artist):
        row = N("section", "", actions=["click", "showContextMenu"], children=[
            N("section", "", actions=["clickAncestor"], children=[N("static", "1")]),
            N("section", title, actions=["clickAncestor"], children=[N("static", title)]),
            N("section", artist, actions=["clickAncestor"], children=[N("static", artist)])])
        self.win.children.append(row)
        return row

    def test_unnamed_row_gets_label_and_can_be_matched_by_several_words(self):
        self.lx_row("Alicia", "Lorien Testard")
        self.lx_row("Alicia", "Alicia Keys")
        lines = self.route.observe()["nodes"]
        self.assertIn('section "" label="1 | Alicia | Lorien Testard" actions=click,menu',
                      [l.split(" ", 1)[1] for l in lines])
        r = self.route.act({"name_contains": "Alicia | Lorien", "action": "menu"})
        self.assertEqual(r["route"], "atspi")
        self.assertEqual(self.be.done, [("", "showContextMenu")])
        r = self.route.act({"name_contains": "Alicia", "role": "section", "action": "menu"})
        self.assertEqual(r["reason"], "ambiguous")

    def test_big_container_gets_no_label_and_outer_match_is_dropped(self):
        row = self.lx_row("Alicia", "Lorien Testard")
        filler = [N("static", "x%d" % i) for i in range(45)]
        page = N("section", "", actions=["click"], children=[row, *filler])
        self.win.children.remove(row)
        self.win.children.append(page)
        outer = N("section", "", actions=["click"], children=[row])   # small wrapper around the row
        page.children[0] = outer
        lines = self.route.observe()["nodes"]
        self.assertFalse(any("x44" in l and "label=" in l for l in lines))
        r = self.route.act({"name_contains": "Alicia | Lorien"})
        self.assertEqual(r["route"], "atspi")             # wrapper dropped as ancestor of the row
        self.assertIn('label="1 | Alicia | Lorien Testard"', r["element"])

    def test_static_repeating_parent_name_is_not_listed(self):
        self.lx_row("Alicia", "Lorien Testard")
        lines = self.route.observe()["nodes"]
        self.assertEqual(sum('static "Alicia"' in l for l in lines), 0)
        self.assertEqual(sum('section "Alicia"' in l for l in lines), 1)

    def test_menu_on_element_without_menu_action_falls_back(self):
        r = self.route.act({"name": "7", "action": "menu"})
        self.assertEqual(r["reason"], "no_menu_action")

    def test_window_matches_for_key_guard(self):
        self.assertEqual(window_matches(self.be, "calculator", "Calc"),
                         (True, {"app": "gnome-calculator", "window": "Calculator"}))
        ok, seen = window_matches(self.be, "ptyxis")             # ptyxis is open but not active
        self.assertFalse(ok)
        self.assertEqual(seen, {"app": "gnome-calculator", "window": "Calculator"})
        self.assertFalse(window_matches(self.be, None, "notes.txt")[0])
        self.win.states.discard("active")
        self.assertEqual(window_matches(self.be, "calculator"), (False, {"app": None, "window": None}))

    def test_stale_active_chromium_window_does_not_win(self):
        chrome_win = N("frame", "Muse - Google Chrome", states={"active"})
        chrome_win.states.discard("showing")                   # stale: active but not showing
        self.be._apps.insert(1, ("Google Chrome", N("application", "Google Chrome", children=[chrome_win])))
        self.assertEqual(self.route.observe()["window"], "Calculator")
        self.assertTrue(window_matches(self.be, "calculator")[0])
        self.assertFalse(window_matches(self.be, "chrome")[0])

    def test_key_guard_uses_the_real_foreground_not_a_stale_target(self):
        tg_win = N("filler", "Telegram", states={"active"})
        tg_win.states.discard("showing")                       # stale ACTIVE on the target app
        self.be._apps.append(("TelegramDesktop", N("application", "TelegramDesktop", children=[tg_win])))
        ok, seen = window_matches(self.be, "telegram")
        self.assertFalse(ok)
        self.assertEqual(seen["app"], "gnome-calculator")

    def test_x11_title_bar_does_not_hide_the_real_app(self):
        """VLC, 2026-11-23: Mutter's title bar for an X11 window is its own app and also ACTIVE."""
        self.win.states.discard("active")
        frames = N("application", "mutter-x11-frames", children=[N("frame", "VLC media player", states={"active"})])
        vlc = N("application", "vlc", children=[N("frame", "VLC media player", states={"active"})])
        self.be._apps.insert(1, ("mutter-x11-frames", frames))
        self.be._apps.append(("vlc", vlc))
        self.assertEqual(window_matches(self.be, "vlc"), (True, {"app": "vlc", "window": "VLC media player"}))
        self.be._apps.pop()                                    # an X11 app without its own tree
        ok, seen = window_matches(self.be, "vlc")
        self.assertFalse(ok)
        self.assertEqual(seen["app"], "mutter-x11-frames")

    def test_spin_button_is_set_through_value_not_text(self):
        """Clocks, Gate 3: writing "59" into the minutes text showed 59 but kept 51."""
        spin = N("spin button", "Minutes", text="51", editable=True, states={"editable", "single line"})
        spin.value = 51.0
        self.win.children.append(spin)
        self.assertIn('value=51', "\n".join(self.route.observe()["nodes"]))
        r = self.route.act({"name": "Minutes", "action": "set_text", "text": "59"})
        self.assertEqual((r["action"], r["verified"]), ("set_value", "atspi_state"))
        self.assertEqual(spin.value, 59.0)
        self.assertEqual(self.be.set_calls, [("Minutes", 59.0)])
        r = self.route.act({"name": "Minutes", "action": "set_text", "text": "half past"})
        self.assertEqual(r["reason"], "not_a_number")

    def test_unnamed_slider_is_listed_with_its_value(self):
        """VLC's volume slider has no name and no action, so observe used to hide it."""
        vol = N("slider", "")
        vol.value = 0.0
        self.win.children.append(vol)
        self.assertIn('slider "" value=0', "\n".join(self.route.observe()["nodes"]))

    def test_spin_button_that_ignores_the_value_is_not_verified(self):
        spin = N("spin button", "Minutes", text="51", editable=True, states={"editable", "single line"})
        spin.value = 51.0
        self.win.children.append(spin)
        self.be.set_value = lambda h, v: True               # the app refuses the change
        r = self.route.act({"name": "Minutes", "action": "set_text", "text": "59", "timeout_ms": 300})
        self.assertEqual(r["verified"], "none")
        self.assertEqual(r["observed"], {"value": 51.0})

    def test_ambiguous_match_says_how_to_pick_one_and_the_ref_works(self):
        self.win.children.append(N("panel", children=[N("push button", "7", actions=["click"])]))
        r = self.route.act({"name": "7"})
        self.assertEqual(r["reason"], "ambiguous")
        self.assertIn("ref", r["detail"])
        ref = r["candidates"][1].split()[0]
        r2 = self.route.act({"ref": ref, "snapshot": r["snapshot"]})
        self.assertEqual((r2["route"], r2["acted"]), ("atspi", True))

    def test_two_showing_active_windows_are_ambiguous(self):
        other = N("frame", "Other", states={"active"})
        self.be._apps.append(("ptyxis2", N("application", "ptyxis2", children=[other])))
        ok, seen = window_matches(self.be, "calculator")
        self.assertFalse(ok)
        self.assertTrue(seen["ambiguous"])

    def test_password_field_is_masked_and_refused(self):
        pw = N("password text", "Password", text="hunter2", editable=True, states={"editable", "single line"})
        self.win.children.append(pw)
        self.assertNotIn("hunter2", "\n".join(self.route.observe()["nodes"]))
        r = self.route.act({"name": "Password", "action": "set_text", "text": "x"})
        self.assertEqual(r["reason"], "password_field")

    def test_ref_from_observe_works_once_window_unchanged(self):
        nodes = self.route.observe()["nodes"]
        ref = next(l.split()[0] for l in nodes if '"7"' in l)
        r = self.route.act({"ref": ref})
        self.assertEqual(r["route"], "atspi")
        self.assertEqual(self.be.done, [("7", "click")])

    def test_ref_is_stale_after_window_change_or_new_snapshot(self):
        obs = self.route.observe()
        ref = next(l.split()[0] for l in obs["nodes"] if '"7"' in l)
        self.route.observe()
        self.assertEqual(self.route.act({"ref": ref, "snapshot": obs["snapshot"]})["reason"], "stale_ref")
        self.win.states.discard("active")
        self.assertEqual(self.route.act({"ref": ref})["reason"], "stale_ref")
        self.assertEqual(self.be.done, [])

    def test_bad_requests_raise(self):
        for bad in ({"action": "press"}, {"name": "7", "action": "drag"},
                    {"name": "7", "action": "set_text"}, {"name": "7", "timeout_ms": 99999}):
            with self.assertRaises(A11yError):
                self.route.act(bad)


class TypeTextTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.clip = ("text/plain;charset=utf-8", b"owner text")

    def run_tool(self, cmd, data=None, timeout=2.0):
        self.calls.append((cmd[0], cmd[1:], data))
        if cmd[:2] == ["wl-paste", "--list-types"]:
            return 0, (self.clip[0] + "\n").encode() if self.clip else b""
        if cmd[0] == "wl-paste":
            return 0, self.clip[1]
        if cmd[:2] == ["wl-copy", "--type"]:
            self.clip = (cmd[2], data)
        return 0, b""

    def test_ascii_uses_keys_and_leaves_clipboard_alone(self):
        typed = []
        how = type_text("Alicia", typed.append, lambda: None, lambda: True, run=self.run_tool,
                        sleep=lambda s: None)
        self.assertEqual((how, typed, self.calls), ("keys", ["Alicia"], []))

    def test_accented_text_is_pasted_and_clipboard_restored_after_it_arrived(self):
        order = []
        def paste():
            order.append(("paste", self.clip[1]))
        def arrived():
            order.append(("arrived", self.clip[1]))
            return True
        how = type_text("Lumière – à", lambda t: self.fail("keys used"), paste, arrived,
                        run=self.run_tool, sleep=lambda s: None)
        self.assertEqual(how, "paste")
        self.assertEqual(order, [("paste", "Lumière – à".encode()), ("arrived", "Lumière – à".encode())])
        self.assertEqual(self.clip, ("text/plain;charset=utf-8", b"owner text"))

    def test_image_clipboard_is_restored_with_its_type(self):
        self.clip = ("image/png", b"\x89PNG...")
        type_text("é", None, lambda: None, lambda: True, run=self.run_tool, sleep=lambda s: None)
        self.assertEqual(self.clip, ("image/png", b"\x89PNG..."))

    def test_empty_clipboard_is_cleared_afterwards(self):
        self.clip = None
        type_text("é", None, lambda: None, lambda: True, run=self.run_tool, sleep=lambda s: None)
        self.assertEqual(self.calls[-1][:2], ("wl-copy", ["--clear"]))


class SummaryTest(unittest.TestCase):
    def test_counts_unverified_steps_including_enter(self):
        res = [{"op": "observe", "route": "atspi", "snapshot": 1, "count": 9},
               {"op": "observe", "route": "fallback", "reason": "no_active_window"},
               {"route": "atspi", "acted": True, "verified": "atspi_state"},
               {"route": "atspi", "acted": True, "verified": "none", "element": "e18"},
               {"route": "atspi", "acted": True, "verified": "atspi_state", "enter": "sent",
                "after_enter": {"verified": "none"}},
               {"route": "fallback", "reason": "not_found"},
               {"op": "zoom", "route": "screenshot", "zoom": "z1"},
               {"op": "click_in_zoom", "route": "screenshot", "acted": True, "verified": "none"},
               {"op": "click_in_zoom", "route": "refused", "reason": "zoom_used"}]
        s = summarize(res)
        self.assertEqual(s["refused"], 1)
        self.assertEqual(s["actions"], 6)
        res = res[:6]
        s = summarize(res)
        self.assertEqual((s["actions"], s["verified"], s["unverified"], s["fallback"]), (4, 1, 2, 1))
        self.assertEqual([u["index"] for u in s["unverified_steps"]], [3, 4, 5])


if __name__ == "__main__":
    unittest.main()


class ShellMenuTest(unittest.TestCase):
    """Probed 2026-11-25: the Shell stage is ACTIVE, not FOCUSED, while a top-bar menu is open."""

    def _be(self, states):
        stage = N("window", "Main stage", states=states)
        shell = N("application", "gnome-shell", children=[stage])
        return FakeBackend([("gnome-shell", shell)])

    def test_states(self):
        from aimlayer.a11y import shell_menu_open
        self.assertTrue(shell_menu_open(self._be(["active", "showing"])))
        self.assertFalse(shell_menu_open(self._be(["focused", "showing"])))
        self.assertIsNone(shell_menu_open(FakeBackend([])))

    def test_only_the_main_stage_counts(self):
        from aimlayer.a11y import shell_menu_open
        other = N("window", "Overlay", states=["active"])
        stage = N("window", "Main stage", states=["focused"])
        be = FakeBackend([("gnome-shell", N("application", "gnome-shell", children=[other, stage]))])
        self.assertFalse(shell_menu_open(be))
        be = FakeBackend([("gnome-shell", N("application", "gnome-shell", children=[other]))])
        self.assertIsNone(shell_menu_open(be))
