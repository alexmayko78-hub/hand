"""AT-SPI route: observe the active window, act on one element, verify by reading state back.

Rules (see .kiro/steering): AT-SPI coordinates are never used for clicking. An action's own
"ok" is never evidence; success needs a state read-back that shows the expected result.
Only elements that are showing and enabled in the active window are acted on.

This file has no dependency on the rest of the package so the GUI helper can load it as is.
The real backend needs PyGObject with Atspi 2.0; tests use a fake backend with the same methods.
"""
from __future__ import annotations

import threading
import time

WINDOW_ROLES = ("frame", "window", "dialog", "alert", "file chooser")
TEXT_ROLES = ("text", "entry", "password text", "terminal", "paragraph", "document text")
# Action names that press or activate an element, in order of preference (compared lowercase).
PRESS_ACTIONS = ("click", "press", "activate", "dodefault", "open", "jump", "toggle")
MENU_ACTIONS = ("showcontextmenu", "menu.popup")
FOCUS_ACTIONS = ("setfocus", "focus")
LABEL_MAX = 120
SHOWN_STATES = ("focused", "checked", "selected", "pressed", "expanded", "editable", "active")
MAX_NODES = 300
MAX_WALK = 4000
TEXT_PREVIEW = 60
DEFAULT_TIMEOUT_S = 3.0
POLL_S = 0.15


class A11yError(Exception):
    """Bad request (wrong arguments). Not used for 'element not found', which is a fallback."""


# ---------------------------------------------------------------- backend (real AT-SPI)

class AtspiBackend:
    """Thin wrapper over gi.repository.Atspi. Every method takes an Atspi.Accessible."""

    def __init__(self):
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
        self.A = Atspi
        if not Atspi.is_initialized():
            Atspi.init()
        self._states = {}
        for nick in ("active", "showing", "visible", "enabled", "sensitive", "focused", "checked",
                     "selected", "pressed", "expanded", "editable", "single_line", "multi_line"):
            st = getattr(Atspi.StateType, nick.upper(), None)
            if st is not None:
                self._states[nick.replace("_", " ")] = st

    def apps(self):
        d = self.A.get_desktop(0)
        out = []
        for i in range(d.get_child_count()):
            a = d.get_child_at_index(i)
            if a is not None:
                out.append(a)
        return out

    def refresh(self, h):
        try:
            h.clear_cache()
        except Exception:
            pass

    def name(self, h):
        try:
            return h.get_name() or ""
        except Exception:
            return ""

    def role(self, h):
        try:
            return h.get_role_name() or ""
        except Exception:
            return ""

    def states(self, h):
        try:
            ss = h.get_state_set()
        except Exception:
            return frozenset()
        return frozenset(k for k, st in self._states.items() if ss.contains(st))

    def children(self, h):
        try:
            n = h.get_child_count()
        except Exception:
            return []
        out = []
        for i in range(min(n, 500)):
            try:
                c = h.get_child_at_index(i)
            except Exception:
                c = None
            if c is not None:
                out.append(c)
        return out

    def actions(self, h):
        try:
            return [self.A.Action.get_action_name(h, i) or "" for i in range(self.A.Action.get_n_actions(h))]
        except Exception:
            return []

    def editable(self, h):
        try:
            return h.get_editable_text_iface() is not None
        except Exception:
            return False

    def text(self, h):
        try:
            if h.get_text_iface() is None:
                return None
            return self.A.Text.get_text(h, 0, self.A.Text.get_character_count(h))
        except Exception:
            return None

    def do_action(self, h, index):
        return bool(self.A.Action.do_action(h, index))

    def set_text(self, h, text):
        return bool(self.A.EditableText.set_text_contents(h, text))

    def value(self, h):
        """Current number of a spin button or slider (AT-SPI Value), or None."""
        try:
            if h.get_value_iface() is None:
                return None
            return float(self.A.Value.get_current_value(h))
        except Exception:
            return None

    def set_value(self, h, v):
        return bool(self.A.Value.set_current_value(h, float(v)))

    def same(self, a, b):
        return a == b

    def pid(self, h):
        """Process id of an application node (used by cleanup to tell new processes apart)."""
        try:
            return int(h.get_process_id())
        except Exception:
            return -1


# ---------------------------------------------------------------- snapshot

class Snapshot:
    def __init__(self, sid, app, window, title, nodes, handles):
        self.id = sid
        self.app = app            # app name
        self.window = window      # backend handle of the window
        self.title = title
        self.nodes = nodes        # list of dicts, one per listed element
        self.handles = handles    # ref -> backend handle

    def lines(self):
        return [node_line(n) for n in self.nodes]


def node_line(n, with_ref=True):
    parts = [n["ref"]] if with_ref else []
    parts.append(n["role"])
    parts.append(_q(n["name"]))
    if n.get("label"):
        lab = n["label"]
        parts.append("label=" + _q(lab if len(lab) <= LABEL_MAX else lab[:LABEL_MAX] + "...", LABEL_MAX + 3))
    if n.get("text") is not None:
        parts.append("text=" + _q(n["text"]))
    if n.get("value") is not None:
        parts.append("value=" + _fmt_value(n["value"]))
    if n["actions"]:
        parts.append("actions=" + ",".join(n["actions"]))
    if n["states"]:
        parts.append("[" + ",".join(n["states"]) + "]")
    return " ".join(parts)


def _q(s, limit=TEXT_PREVIEW):
    s = s.replace("\n", " ")
    return '"' + (s if len(s) <= limit else s[:limit] + "...") + '"'


X11_FRAMES = "mutter-x11-frames"


def active_windows(be, app=None):
    """[(app_name, window, title, showing)] for every top-level window that claims ACTIVE.
    app (optional) keeps only apps whose name contains it (case-insensitive)."""
    want = app.lower() if app else None
    out = []
    for a in be.apps():
        an = be.name(a)
        if an == "gnome-shell":
            continue
        if want and want not in an.lower():
            continue
        # Direct children of an application are its top-level windows. Qt reports them with
        # role "filler" (Telegram, 2026-11-21), so the role is not checked.
        for w in be.children(a):
            st = be.states(w)
            if "active" in st:
                out.append((an, w, be.name(w), "showing" in st))
    # An X11 window's title bar is drawn by Mutter and listed as its own app, mutter-x11-frames,
    # which claims ACTIVE next to the real app (VLC, 2026-11-23). It never takes keys. Keep it only
    # when the X11 app itself has no tree, so there is still something to name.
    real = [c for c in out if c[0] != X11_FRAMES]
    return real if real else out


def find_active_window(be, app=None):
    """(app_name, window_handle, title) of the active window, or None.

    Several windows can claim ACTIVE at once: Chromium keeps a stale ACTIVE on a window that is
    no longer in front, but then it is not SHOWING (2026-11-22). A showing window is preferred.
    app (optional) narrows the search to apps whose name contains it (case-insensitive)."""
    cands = active_windows(be, app)
    if not cands:
        return None
    showing = [c for c in cands if c[3]]
    best = (showing or cands)[0]
    return best[0], best[1], best[2]


def foreground(be):
    """(found, ambiguous): the window in front, and whether more than one showing window of
    different apps claims ACTIVE (then nobody can tell which one gets the keys)."""
    cands = active_windows(be)
    showing = [c for c in cands if c[3]]
    apps = {c[0] for c in showing}
    found = find_active_window(be)
    return found, len(apps) > 1


def window_matches(be, app=None, window=None):
    """(ok, seen) for a key guard: is the active window the one the caller means to type into?
    app is part of the AT-SPI app name, window part of the window title (case-insensitive).
    seen names the window that is really active, so a refusal can say where the keys would go."""
    # Compare with the window really in front, not with "an active window of that app": a
    # stale ACTIVE state on the target app must not let keys through.
    found, ambiguous = foreground(be)
    seen = {"app": found[0] if found else None, "window": found[2] if found else None}
    if found is None or ambiguous:
        if ambiguous:
            seen["ambiguous"] = True
        return False, seen
    if app and app.lower() not in (found[0] or "").lower():
        return False, seen
    if window and window.lower() not in (found[2] or "").lower():
        return False, seen
    return True, seen


def _usable(states):
    return "showing" in states and ("enabled" in states or "sensitive" in states)


def _press_actions(names):
    return [n for n in names if n.lower() in PRESS_ACTIONS]


def describe(be, h):
    role = be.role(h)
    states = be.states(h)
    acts = _press_actions(be.actions(h))
    # The EDITABLE state decides, not the interface: GNOME Shell's top-bar labels (clock,
    # battery) expose EditableText too (seen 2026-11-20). Writing must need both.
    ed = "editable" in states and be.editable(h)
    text = None
    if role in TEXT_ROLES or ed:
        text = "***" if role == "password text" else (be.text(h) or "")
    shown = [s for s in SHOWN_STATES if s in states]
    if "showing" in states and not ("enabled" in states or "sensitive" in states):
        shown.append("disabled")
    all_acts = [a.lower() for a in be.actions(h)]
    if any(a in MENU_ACTIONS for a in all_acts):
        acts = acts + ["menu"]
    if not acts and any(a in FOCUS_ACTIONS for a in all_acts):
        acts = ["focus"]                      # Qt buttons: press = focus + Enter (see _focus_press)
    value = None
    if role in VALUE_ROLES and hasattr(be, "value"):
        value = be.value(h)
    return {"role": role, "name": be.name(h), "text": text, "actions": acts, "label": "",
            "states": shown, "editable": ed, "value": value,
            "single_line": "single line" in states, "_states": states}


# Spin buttons and sliders hold a number (AT-SPI Value). Writing their text does not commit it:
# Clocks showed "59" while the alarm kept 51 (Gate 3, probe 2026-11-23). They are set through Value.
VALUE_ROLES = ("spin button", "slider")


def _number(text):
    try:
        v = float(text.strip())
    except (ValueError, AttributeError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def _fmt_value(v):
    return ("%d" % v) if v == int(v) else ("%g" % v)


INTERACTIVE = ("button", "check", "radio", "menu item", "list item", "page tab", "link", "combo",
               "entry", "slider", "spin", "switch", "tree item", "toggle")


def _listed(d):
    """Named, texty or editable elements, unnamed controls, and unnamed clickable containers
    that got a label from their content (list rows in web apps). Chromium gives every unnamed
    panel a doDefault action; those are noise."""
    if d["name"] or d["text"] or d["label"] or "editable" in d["_states"]:
        return True
    if d.get("value") is not None:
        return True                        # unnamed sliders (VLC volume) are still settable
    return bool(d["actions"]) and any(k in d["role"] for k in INTERACTIVE)


def _content_label(be, h, limit=40):
    """Names of the descendants of h, joined, for an unnamed clickable container such as a list
    row. Returns "" for big containers (more than `limit` descendants): those are page areas."""
    parts, stack, seen = [], list(reversed(be.children(h))), 0
    while stack:
        if seen >= limit:
            return ""
        c = stack.pop()
        seen += 1
        nm = be.name(c).strip()
        if nm and (not parts or parts[-1] != nm):
            parts.append(nm)
        stack.extend(reversed(be.children(c)))
    return " | ".join(parts)


def take_snapshot(be, sid, app_name, window, title):
    be.refresh(window)
    nodes, handles, seen = [], {}, 0
    stack = [(window, "", ())]          # (handle, parent name, refs of listed ancestors)
    while stack and seen < MAX_WALK:
        h, parent_name, anc = stack.pop()
        seen += 1
        st = be.states(h)
        if h is not window and "showing" not in st:
            continue                      # hidden subtree: not listed, not actionable
        d = describe(be, h)
        if (not d["name"] and d["role"] not in TEXT_ROLES
                and any(a in ("click", "press") for a in d["actions"])):
            d["label"] = _content_label(be, h)
        # Chromium repeats a name on a static child ("section Alicia" > "static Alicia").
        dup = bool(d["name"]) and d["name"] == parent_name and "editable" not in d["_states"]
        child_anc = anc
        if h is not window and _listed(d) and not dup and len(nodes) < MAX_NODES:
            ref = "e%d" % (len(nodes) + 1)
            d["ref"] = ref
            d["_anc"] = anc
            nodes.append(d)
            handles[ref] = h
            child_anc = anc + (ref,)
        stack.extend((c, d["name"], child_anc) for c in reversed(be.children(h)))
    snap = Snapshot(sid, app_name, window, title, nodes, handles)
    snap.truncated = seen >= MAX_WALK or len(nodes) >= MAX_NODES
    return snap


def match(nodes, name=None, name_contains=None, role=None):
    """name matches the element name exactly. name_contains also searches the label of unnamed
    containers; several words separated by ' | ' must all appear."""
    out = []
    for n in nodes:
        if name is not None and n["name"] != name:
            continue
        if name_contains is not None:
            hay = (n["name"] + " " + n.get("label", "")).lower()
            if not all(w.strip().lower() in hay for w in name_contains.split(" | ")):
                continue
        if role is not None and role.lower() not in n["role"]:
            continue
        out.append(n)
    return out


# ---------------------------------------------------------------- the route

class A11yRoute:
    """observe() and act(). Keeps the latest snapshot so refs from observe can be used once."""

    def __init__(self, backend=None, clock=time.monotonic, sleep=time.sleep, keys=None):
        """keys: optional dict of callables for keyboard input into the focused element:
        "type" (text, arrived) -> "keys"|"paste", where arrived() waits until the field shows
        the text; "enter" (); "clear" () (select all and delete). Needed by action "type" when
        an app has no writable text interface (Chromium/Electron)."""
        self._keys = keys or {}
        self._be = backend
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._last = None
        self._next_id = 1

    @property
    def be(self):
        if self._be is None:
            self._be = AtspiBackend()
        return self._be

    def _snapshot(self, app=None):
        found = find_active_window(self.be, app)
        if found is None:
            return None
        an, w, title = found
        snap = take_snapshot(self.be, self._next_id, an, w, title)
        self._next_id += 1
        return snap

    # ---- observe
    def observe(self, app=None):
        with self._lock:
            snap = self._snapshot(app)
            if snap is None:
                return {"op": "observe", "route": "fallback", "fallback": "screenshot",
                        "reason": "no_active_window",
                        "detail": "no active window" + (" for app %r" % app if app else "")}
            self._last = snap
            return {"op": "observe", "route": "atspi", "snapshot": snap.id, "app": snap.app, "window": snap.title,
                    "count": len(snap.nodes), "truncated": snap.truncated, "nodes": snap.lines(),
                    "a11y_empty": len(snap.nodes) == 0}

    # ---- act
    def act(self, req):
        if not isinstance(req, dict):
            raise A11yError("request must be an object")
        action = req.get("action", "press")
        if action not in ("press", "set_text", "type", "menu"):
            raise A11yError("action must be press|set_text|type|menu")
        if action in ("set_text", "type") and (not isinstance(req.get("text"), str)
                                               or len(req["text"]) > 2000):
            raise A11yError("%s needs text (at most 2000 characters)" % action)
        if not any(req.get(k) is not None for k in ("ref", "name", "name_contains")):
            raise A11yError("give ref, name or name_contains")
        timeout = req.get("timeout_ms", int(DEFAULT_TIMEOUT_S * 1000))
        if type(timeout) is not int or not 0 <= timeout <= 15000:
            raise A11yError("timeout_ms must be 0..15000")
        with self._lock:
            return self._act(req, action, timeout / 1000.0)

    def _fallback(self, reason, detail="", **extra):
        out = {"route": "fallback", "fallback": "screenshot", "reason": reason, "acted": False}
        if detail:
            out["detail"] = detail
        out.update(extra)
        return out

    def _resolve(self, req):
        """(snapshot, node, handle) or a fallback dict."""
        be = self.be
        app = req.get("app")
        if req.get("ref") is not None:
            last = self._last
            if last is None or (req.get("snapshot") is not None and req.get("snapshot") != last.id):
                return self._fallback("stale_ref", "observe again; refs belong to the latest snapshot")
            h = last.handles.get(req["ref"])
            if h is None:
                return self._fallback("stale_ref", "unknown ref %r" % req["ref"])
            found = find_active_window(be, app)
            if found is None or not be.same(found[1], last.window):
                return self._fallback("stale_ref", "the active window changed since the snapshot")
            old = next(n for n in last.nodes if n["ref"] == req["ref"])
            now = describe(be, h)
            if now["role"] != old["role"] or now["name"] != old["name"] or "showing" not in now["_states"]:
                return self._fallback("stale_ref", "element changed since the snapshot")
            now["ref"] = old["ref"]
            return last, now, h
        snap = self._snapshot(app)
        if snap is None:
            return self._fallback("no_active_window")
        self._last = snap
        cands = match(snap.nodes, req.get("name"), req.get("name_contains"), req.get("role"))
        if action_filter(req) == "menu":
            pressable = [c for c in cands if "menu" in c["actions"]]
            cands = pressable or cands
        elif action_filter(req) == "press":
            pressable = [c for c in cands if [a for a in c["actions"] if a not in ("menu", "focus")]]
            if not pressable:
                pressable = [c for c in cands if "focus" in c["actions"]]
            if pressable:
                cands = pressable
        else:
            editable = [c for c in cands if "editable" in c["_states"]]
            if editable:
                cands = editable
        if len(cands) > 1:                 # keep the innermost: drop ancestors of other matches
            inner = set()
            for c in cands:
                inner.update(c.get("_anc", ()))
            cands = [c for c in cands if c["ref"] not in inner]
        if not cands:
            return self._fallback("not_found", snapshot=snap.id, window=snap.title)
        if len(cands) > 1:
            return self._fallback("ambiguous", "several elements match; call again with "
                                  "\"ref\" set to the first word of the candidate you mean (e12)",
                                  snapshot=snap.id, window=snap.title,
                                  candidates=[node_line(c) for c in cands[:10]])
        node = cands[0]
        return snap, node, snap.handles[node["ref"]]

    def _act(self, req, action, timeout):
        be = self.be
        r = self._resolve(req)
        if isinstance(r, dict):
            return r
        snap, node, h = r
        line = node_line(node)
        if not _usable(node["_states"]):
            return self._fallback("not_enabled", line)
        before = set(node_line(n, with_ref=False) for n in snap.nodes)
        if action == "press" and node["role"] in TEXT_ROLES and "editable" in node["_states"]:
            # a focus-only text field would get focus plus Enter, and Enter sends a chat message
            # (Telegram, 2026-11-22: the empty field only stayed safe because it was empty)
            return self._fallback("text_field", "pressing a text field sends Enter into it; use "
                                  "action type", element=line)
        if action in ("press", "menu"):
            acts = be.actions(h)
            wanted = MENU_ACTIONS if action == "menu" else PRESS_ACTIONS
            idx = next((i for i, a in enumerate(acts) if a.lower() in wanted), None)
            if idx is None and action == "menu":
                return self._fallback("no_menu_action", line, actions=acts)
            if idx is None:
                r = self._focus_press(h, line, acts, req)
                if isinstance(r, dict):
                    return r
                ok, used = True, r
            else:
                ok = be.do_action(h, idx)
                used = acts[idx]
        else:
            if node["role"] == "password text":
                return self._fallback("password_field", line)
            if node.get("value") is not None:
                num = _number(req["text"])
                if num is None:
                    return self._fallback("not_a_number", "this %s holds a number; give the number "
                                          "as text" % node["role"], element=line)
                ok = be.set_value(h, num)
                out = {"route": "atspi", "acted": True, "action": "set_value", "element": line,
                       "snapshot": snap.id, "window": snap.title, "call_returned": ok}
                req = dict(req, expect=req.get("expect") or {"_self_value": num})
                out.update(self._verify(req, action, snap, h, before, timeout))
                return out
            if "editable" not in node["_states"]:
                return self._fallback("not_editable", line)
            current = be.text(h) or ""
            if current and not node["single_line"] and req.get("replace") is not True:
                return self._fallback("field_not_empty", "multi-line field already has text; "
                                      "writing would replace it (pass replace=true only for a "
                                      "field the task owns)", element=line)
            if node["editable"]:
                ok = be.set_text(h, req["text"])
                used = "set_text"
            elif action == "type" and "type" in self._keys:
                r = self._type_by_keys(h, node, line, current, req["text"])
                if isinstance(r, dict):
                    return r
                ok, used = True, r
            else:
                return self._fallback("not_editable", "no writable text interface; use "
                                      "action type", element=line)
        out = {"route": "atspi", "acted": True, "action": used, "element": line,
               "snapshot": snap.id, "window": snap.title, "call_returned": ok}
        out.update(self._verify(req, action, snap, h, before, timeout))
        if action in ("set_text", "type") and req.get("expect") is None and not req.get("enter"):
            out["diff"] = self._diff(req.get("app"), before)
        if action in ("set_text", "type") and req.get("enter"):
            if out.get("verified") != "atspi_state":
                out["enter"] = "not sent: text not verified"
            elif "enter" not in self._keys:
                out["enter"] = "not sent: no keyboard"
            elif not self._still_focused(h, req.get("app")):
                out["enter"] = "not sent: field lost focus"
            else:
                self._keys["enter"]()
                out["enter"] = "sent"
                after = req.get("expect_after_enter")
                if after is not None:
                    met, seen = self._poll(after, snap, h, req.get("app"), timeout)
                    out["after_enter"] = {"expect_met": met, "observed": seen,
                                          "verified": "atspi_state" if met else "none"}
                else:
                    self._sleep(min(timeout, 1.0))
                    out["after_enter"] = {"verified": "none",
                                          "diff": self._diff(req.get("app"), before)}
        return out

    def _still_focused(self, h, app):
        be = self.be
        be.refresh(h)
        found = find_active_window(be, app)
        return bool(found) and "focused" in be.states(h)

    def _type_by_keys(self, h, node, line, current, text):
        """Focus the element through AT-SPI, confirm the focus, then type with the keyboard."""
        be = self.be
        if "focused" not in node["_states"]:
            acts = be.actions(h)
            idx = next((i for i, a in enumerate(acts) if a.lower() in PRESS_ACTIONS), None)
            if idx is None:
                return self._fallback("cannot_focus", line, actions=acts)
            be.do_action(h, idx)
            t0 = self._clock()
            while "focused" not in be.states(h):
                if self._clock() - t0 > 1.0:
                    return self._fallback("cannot_focus", line)
                self._sleep(POLL_S)
                be.refresh(h)
        if not self._still_focused(h, None):
            return self._fallback("cannot_focus", line)
        if current:
            if "clear" not in self._keys:
                return self._fallback("field_not_empty", "cannot clear without keyboard", element=line)
            self._keys["clear"]()

        def arrived(timeout=1.5):
            t0 = self._clock()
            while True:
                be.refresh(h)
                if (be.text(h) or "") == text:
                    return True
                if self._clock() - t0 >= timeout:
                    return False
                self._sleep(0.05)

        how = self._keys["type"](text, arrived)
        return "type_" + (how or "keys")

    def _focus_press(self, h, line, acts, req):
        """Press a control that only offers focus (Qt buttons in Telegram): focus it through
        AT-SPI, confirm it has focus in the active window, then send Enter (or Space with
        key="space"). Tested 2026-11-22: Telegram's paperclip opens the file chooser this way;
        Space does nothing there."""
        be = self.be
        fidx = next((i for i, a in enumerate(acts) if a.lower() in FOCUS_ACTIONS), None)
        key = req.get("key", "enter")
        if key not in ("enter", "space"):
            raise A11yError("key must be enter|space")
        if fidx is None or key not in self._keys:
            return self._fallback("no_press_action", line, actions=acts)
        be.do_action(h, fidx)
        t0 = self._clock()
        while True:
            be.refresh(h)
            if "focused" in be.states(h):
                break
            if self._clock() - t0 > 1.0:
                return self._fallback("cannot_focus", line)
            self._sleep(0.05)
        if not self._still_focused(h, req.get("app")):
            return self._fallback("cannot_focus", "focused, but its window is not in front", element=line)
        self._keys[key]()
        return "focus+" + key

    def _poll(self, expect, snap, h, app, timeout):
        t0 = self._clock()
        while True:
            met, seen = self._check(expect, snap, h, app)
            if met or self._clock() - t0 >= timeout:
                return met, seen
            self._sleep(POLL_S)

    # ---- verification
    def _verify(self, req, action, snap, h, before, timeout):
        be = self.be
        expect = req.get("expect")
        if action in ("set_text", "type") and expect is None:
            expect = {"_self_text": req["text"]}
        t0 = self._clock()
        last_diff = None
        while True:
            if expect is not None:
                met, seen = self._check(expect, snap, h, req.get("app"))
                if met:
                    return {"verified": "atspi_state", "expect_met": True, "observed": seen,
                            "waited_ms": int((self._clock() - t0) * 1000)}
            else:
                last_diff = self._diff(req.get("app"), before)
                if last_diff and (last_diff["added"] or last_diff["removed"] or last_diff["window_changed"]):
                    return {"verified": "none", "changed": True, "diff": last_diff,
                            "waited_ms": int((self._clock() - t0) * 1000),
                            "note": "no expect given: change seen but not verified"}
            if self._clock() - t0 >= timeout:
                break
            self._sleep(POLL_S)
        if expect is not None:
            return {"verified": "none", "expect_met": False, "observed": seen,
                    "waited_ms": int((self._clock() - t0) * 1000), "next": "screenshot",
                    "diff": self._diff(req.get("app"), before)}
        return {"verified": "none", "changed": False, "diff": last_diff,
                "waited_ms": int((self._clock() - t0) * 1000), "next": "screenshot"}

    def check_expect(self, expect, app=None, timeout=DEFAULT_TIMEOUT_S):
        """(met, observed) for an expect that does not name a field (used after a screenshot click)."""
        if "_self_text" in expect or "_self_value" in expect:
            raise A11yError("check_expect cannot check the text of a field")
        with self._lock:
            return self._poll(expect, None, None, app, timeout)

    def _check(self, expect, snap, h, app):
        be = self.be
        if "_self_value" in expect:
            be.refresh(h)
            v = be.value(h)
            return v is not None and abs(v - expect["_self_value"]) < 1e-6, {"value": v}
        if "_self_text" in expect:
            be.refresh(h)
            t = be.text(h)
            want = expect["_self_text"]
            # Text views often hide or add one final newline (GNOME Text Editor, run G).
            same = t == want or (t is not None and t.rstrip("\n") == want.rstrip("\n"))
            return same, {"text": t}
        if "window_title_contains" in expect:
            # A dialog that opens may belong to another app (Telegram's file chooser is Nautilus),
            # so the window in front is checked, whatever its app.
            front, _ = foreground(be)
            title = front[2] if front else None
            ok = title is not None and expect["window_title_contains"].lower() in title.lower()
            return ok, {"window": title, "app": front[0] if front else None}
        found = find_active_window(be, app)
        title = found[2] if found else None
        if found is None:
            return False, {"window": None}
        cur = take_snapshot(be, 0, found[0], found[1], title)
        cands = match(cur.nodes, expect.get("name"), expect.get("name_contains"), expect.get("role"))
        if expect.get("gone"):
            return not cands, {"matches": len(cands)}
        for c in cands:
            if "text" in expect and c.get("text") != expect["text"]:
                continue
            if "text_contains" in expect and expect["text_contains"] not in (c.get("text") or ""):
                continue
            if "state" in expect and expect["state"] not in c["_states"]:
                continue
            return True, {"element": node_line(c)}
        return False, {"matches": len(cands), "first": node_line(cands[0]) if cands else None}

    def _diff(self, app, before):
        found = find_active_window(self.be, app)
        if found is None:
            return {"window_changed": True, "window": None, "added": [], "removed": []}
        cur = take_snapshot(self.be, 0, found[0], found[1], found[2])
        after = set(node_line(n, with_ref=False) for n in cur.nodes)
        return {"window_changed": found[2] != (self._last.title if self._last else None),
                "window": found[2],
                "added": sorted(after - before)[:15], "removed": sorted(before - after)[:15]}


def action_filter(req):
    return req.get("action", "press")


def summarize(results):
    """Count what a batch of results proves, so a controller's report can be checked against it.
    Text actions with Enter count the Enter step too."""
    out = {"actions": 0, "verified": 0, "unverified": 0, "fallback": 0, "refused": 0,
           "unverified_steps": []}
    for i, r in enumerate(results):
        if not isinstance(r, dict) or "route" not in r or r.get("op") in ("observe", "zoom"):
            continue                           # observing and zooming are not actions
        out["actions"] += 1
        if r["route"] == "refused":
            out["refused"] += 1
            out["unverified_steps"].append({"index": i, "why": "refused: %s" % r.get("reason")})
            continue
        if r["route"] == "fallback":
            out["fallback"] += 1
            out["unverified_steps"].append({"index": i, "why": "fallback: %s" % r.get("reason")})
            continue
        steps = [("action", r.get("verified"))]
        if r.get("enter") == "sent":
            steps.append(("enter", (r.get("after_enter") or {}).get("verified")))
        bad = [name for name, v in steps if v != "atspi_state"]
        if bad:
            out["unverified"] += 1
            out["unverified_steps"].append({"index": i, "why": "not verified: " + ",".join(bad),
                                            "element": r.get("element")})
        else:
            out["verified"] += 1
    return out


# ---------------------------------------------------------------- typing text

def _run(cmd, data=None, timeout=2.0):
    """Run a clipboard tool. stdout is captured only for reads: wl-copy forks a daemon that
    keeps inherited pipes open, so capturing its output blocks until the timeout (this is why
    the helper's paste never worked before 2026-11-21)."""
    import subprocess
    if data is None and cmd[0] == "wl-paste":
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout)
        return p.returncode, p.stdout
    p = subprocess.run(cmd, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=timeout)
    return p.returncode, b""


def clipboard_save(run=_run):
    """(mime type, bytes) of the current clipboard, or None if it is empty or unreadable.
    Text is preferred; otherwise the first offered type (for example an image) is kept."""
    try:
        rc, types = run(["wl-paste", "--list-types"])
    except Exception:
        return None
    if rc != 0:
        return None
    offered = [t.strip() for t in types.decode("utf-8", "replace").splitlines() if t.strip()]
    if not offered:
        return None
    text = [t for t in offered if t.startswith("text/plain")]
    mime = text[0] if text else offered[0]
    try:
        rc, data = run(["wl-paste", "--no-newline", "--type", mime] if text else ["wl-paste", "--type", mime])
    except Exception:
        return None
    return (mime, data) if rc == 0 else None


def type_text(text, keys, paste_keys, confirm, run=_run, sleep=time.sleep):
    """Type text into the focused field. ASCII goes through the keyboard (keys). Other text
    (accents, CJK, dashes) cannot be typed by ydotool, so it is pasted: the clipboard is saved,
    set, pasted with paste_keys, and restored only after confirm() has seen the text arrive
    (restoring earlier could paste the old clipboard instead). Returns "keys" or "paste"."""
    if text.isascii():
        keys(text)
        return "keys"
    saved = clipboard_save(run)
    rc, _ = run(["wl-copy", "--type", "text/plain;charset=utf-8"], data=text.encode("utf-8"))
    if rc != 0:
        raise A11yError("could not set the clipboard for pasting")
    try:
        sleep(0.1)
        paste_keys()
        confirm()
    finally:
        if saved:
            run(["wl-copy", "--type", saved[0]], data=saved[1])
        else:
            run(["wl-copy", "--clear"])
    return "paste"


# ---------------------------------------------------------------- focusing an app

def shell_menu_open(be):
    """True when a GNOME Shell menu (top-bar menu, quick settings, a Dock menu) holds the pointer
    grab, False when not, None when the Shell is not found. Probed 2026-11-25 on GNOME 50: the
    Shell's "Main stage" window reports ACTIVE without FOCUSED while such a menu is open, and
    FOCUSED otherwise (also in the overview). Read-only."""
    for a in be.apps():
        if be.name(a) != "gnome-shell":
            continue
        for w in be.children(a):
            if be.name(w) != "Main stage":       # the stage window, not any other Shell child
                continue
            be.refresh(w)
            st = be.states(w)
            return "active" in st and "focused" not in st
    return None


def _shell_prop(value=None):
    """Read, or set then read, GNOME Shell's OverviewActive property. Returns bool or None."""
    import subprocess
    base = ["gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path",
            "/org/gnome/Shell", "--method"]
    if value is not None:
        subprocess.run(base + ["org.freedesktop.DBus.Properties.Set", "org.gnome.Shell",
                               "OverviewActive", "<%s>" % ("true" if value else "false")],
                       capture_output=True, timeout=5)
    p = subprocess.run(base + ["org.freedesktop.DBus.Properties.Get", "org.gnome.Shell",
                               "OverviewActive"], capture_output=True, text=True, timeout=5)
    out = p.stdout.strip()
    return True if "true" in out else False if "false" in out else None


def focus_app(route, app, search, type_text, press_enter, overview=_shell_prop, timeout=4.0):
    """Bring an app's window to the front through the Activities search, then verify.

    Wayland gives no direct way to focus another app's window (grab_focus fails, Shell
    FocusApp is denied). The overview is opened through a D-Bus property. Keys (type_text,
    press_enter) are sent only while the overview is confirmed open, so they cannot reach
    another window. Writing the entry with AT-SPI does not start a search, so the text is typed
    and then read back from the entry. Success means AT-SPI reports an active window of an app
    whose name contains `app`.
    """
    be = route.be
    found = find_active_window(be, app)
    if found:
        return {"route": "atspi", "verified": "atspi_state", "already_active": True,
                "app": found[0], "window": found[2]}
    if overview(True) is not True:
        return {"route": "fallback", "fallback": "screenshot", "reason": "overview_unavailable"}
    try:
        entry = None
        t0 = route._clock()
        while entry is None and route._clock() - t0 < 2.0:
            entry = _shell_search_entry(be)
            if entry is None:
                route._sleep(POLL_S)
        if entry is None:
            return {"route": "fallback", "fallback": "screenshot", "reason": "search_entry_not_found"}
        if be.text(entry):
            return {"route": "fallback", "fallback": "screenshot", "reason": "search_not_empty",
                    "observed": be.text(entry)}
        if overview() is not True:
            return {"route": "fallback", "fallback": "screenshot", "reason": "overview_closed"}
        type_text(search)
        route._sleep(0.6)                                   # let the results update
        if be.text(entry) != search:
            return {"route": "fallback", "fallback": "screenshot", "reason": "search_text_not_set",
                    "observed": be.text(entry)}
        if overview() is not True:
            return {"route": "fallback", "fallback": "screenshot", "reason": "overview_closed"}
        press_enter()
        t0 = route._clock()
        while route._clock() - t0 < timeout:
            found = find_active_window(be, app)
            if found:
                return {"route": "atspi", "verified": "atspi_state", "already_active": False,
                        "app": found[0], "window": found[2],
                        "waited_ms": int((route._clock() - t0) * 1000)}
            route._sleep(POLL_S)
        other = find_active_window(be)
        return {"route": "fallback", "fallback": "screenshot", "reason": "not_focused",
                "verified": "none", "active_now": other[0] if other else None}
    finally:
        if overview() is True:
            overview(False)


def _shell_search_entry(be):
    for a in be.apps():
        if be.name(a) != "gnome-shell":
            continue
        be.refresh(a)
        stack = [a]
        while stack:
            h = stack.pop()
            st = be.states(h)
            if h is not a and "showing" not in st:
                continue
            if "editable" in st and be.editable(h):
                return h
            stack.extend(be.children(h))
    return None
