"""Clean up after a mistaken action (Gate 2, owner option B, 2026-11-22).

Before an attempt the caller records the desktop state; after it, plan_cleanup() compares the two and
returns the steps that undo what the attempt opened by mistake. run_cleanup() runs them one at a time,
re-reads the state after each, and finally checks the state matches the "before" record.

Hard limits (.kiro/specs/gate2-do-and-recover R2.4): nothing that existed before the attempt is closed
or typed into, except Back / Ctrl+W on the one browser tab the mistake changed or opened; no F4 or
Alt+F4; no clipboard. When the layer cannot tell exactly what changed it does not guess: the plan gets
an "incomplete" step with the reason.

Self-contained (stdlib only) so the GUI helper can load it next to aimlayer_a11y.py. The backend is
the a11y backend (apps, name, role, states, children) plus pid(h).
"""
from __future__ import annotations

import json
import time
from collections import Counter

WINDOW_ROLES = ("frame", "window", "dialog", "alert", "file chooser")
POPUP_ROLES = ("menu", "popup menu", "combo box menu")
BROWSERS = ("chrome", "chromium", "firefox")
SKIP_ROLES = ("document web", "document frame")      # page content: large and not needed here
WALK_MAX = 1500
MISTAKES_LOG = "~/.local/state/muse-gui/mistakes.jsonl"


def _walk(be, root, max_nodes=WALK_MAX):
    """Showing descendants of root, breadth first, at most max_nodes, page content skipped."""
    out, queue = [], list(be.children(root))
    while queue and len(out) < max_nodes:
        h = queue.pop(0)
        role = be.role(h)
        if "showing" not in be.states(h):
            continue
        out.append((h, role))
        if role not in SKIP_ROLES:
            queue.extend(be.children(h))
    return out


def is_browser(app_name: str) -> bool:
    return any(b in (app_name or "").lower() for b in BROWSERS)


def snapshot_state(be, walk_apps=()) -> dict:
    """Desktop state as plain data.

    apps:    [[app, pid]] every app on the bus, with or without windows;
    windows: [[app, pid, role, title]] every top-level window;
    front:   [app, pid, title] of the showing active window, or None;
    popups:  {"pid|title": [menu names]} open menus in the front window and in walk_apps' windows;
    tabs:    {"pid|title": {"tabs": [names], "selected": name}} for browser windows whose tab strip is
             exposed; a browser window that is not listed here has an unknown tab state.
    """
    apps, windows, front, popups, tabs = [], [], None, {}, {}
    walk_apps = [a.lower() for a in walk_apps]
    for a in be.apps():
        an = be.name(a)
        if an == "gnome-shell":
            continue
        pid = be.pid(a)
        apps.append([an, pid])
        for w in be.children(a):
            title, st = be.name(w), be.states(w)
            windows.append([an, pid, be.role(w), title])
            is_front = "active" in st and "showing" in st
            if is_front and front is None:
                front = [an, pid, title]
            browser = is_browser(an)
            if not (is_front or browser or any(x in an.lower() for x in walk_apps)):
                continue
            key = "%s|%s" % (pid, title)
            nodes = _walk(be, w)
            menus = [be.name(h) for h, r in nodes if r in POPUP_ROLES]
            if menus:
                popups[key] = menus
            if browser:
                names = [(be.name(h), "selected" in be.states(h)) for h, r in nodes if r == "page tab"]
                if names:
                    tabs[key] = {"tabs": [n for n, _ in names],
                                 "selected": next((n for n, s in names if s), None)}
    return {"time": time.time(), "apps": apps, "windows": windows, "front": front, "popups": popups,
            "tabs": tabs}


def _wkey(w):
    return "%s|%s" % (w[1], w[3])


def diff_states(before: dict, after: dict) -> dict:
    """What changed between two snapshots, as plain data."""
    pids_before = {x[1] for x in before["apps"]}
    b = Counter(tuple(w) for w in before["windows"])
    a = Counter(tuple(w) for w in after["windows"])
    appeared = [list(w) for w in (a - b).elements()]
    vanished = [list(w) for w in (b - a).elements()]
    # a window of the same pid and role that lost one title and gained another changed its title
    retitled = []
    for v in list(vanished):
        same = [w for w in appeared if w[1] == v[1] and w[2] == v[2]]
        if len(same) == 1 and len([x for x in vanished if x[1] == v[1] and x[2] == v[2]]) == 1:
            retitled.append({"from": v, "to": same[0]})
            vanished.remove(v)
            appeared.remove(same[0])
    new_apps = sorted({(x[0], x[1]) for x in after["apps"] if x[1] not in pids_before})
    new_windows = [w for w in appeared if w[1] in pids_before]
    closing = {_wkey(w) for w in appeared}          # new windows and new apps' windows go anyway
    new_popups = {k: [m for m in ms if m not in before["popups"].get(k, [])]
                  for k, ms in after["popups"].items() if k not in closing}
    return {"new_apps": [list(x) for x in new_apps], "new_windows": new_windows, "vanished": vanished,
            "retitled": retitled, "new_popups": {k: v for k, v in new_popups.items() if v},
            "front_before": before["front"], "front_after": after["front"]}


def plan_cleanup(before: dict, after: dict, target_app: str, expect_met: bool = False) -> list:
    """Steps (dicts with "op") that undo the attempt's mistakes, in order. Empty when nothing needs
    undoing. When expect_met, what changed is the expected result and nothing is undone."""
    if expect_met:
        return []
    d = diff_states(before, after)
    steps = []
    for an, pid in d["new_apps"]:
        steps.append({"op": "end_process", "app": an, "pid": pid})
    for key, menus in d["new_popups"].items():
        steps.append({"op": "esc", "window": key, "why": "menu opened: %s" % ", ".join(menus)})
    for w in d["new_windows"]:
        steps.append({"op": "close_new_window", "window": _wkey(w), "app": w[0], "title": w[3]})
    for r in d["retitled"]:
        steps.append(_retitle_step(before, after, r))
    for w in d["vanished"]:
        if w[1] in {x[1] for x in after["apps"]}:
            steps.append({"op": "incomplete", "why": "window closed by the attempt: %s %r" % (w[0], w[3])})
        else:
            steps.append({"op": "incomplete", "why": "app quit during the attempt: %s" % w[0]})
    fb, fa = d["front_before"], d["front_after"]
    others = [s for s in steps if s["op"] != "incomplete"]
    if fa and (not fb or fa[0] != fb[0]) and target_app.lower() not in fa[0].lower() and not others:
        steps.append({"op": "refocus", "app": target_app, "why": "front moved to %s" % fa[0]})
    elif others and fb and target_app.lower() in fb[0].lower():
        steps.append({"op": "refocus", "app": target_app, "why": "back to the target after cleanup"})
    return steps


def _retitle_step(before, after, r):
    old, new = r["from"], r["to"]
    if not is_browser(old[0]):
        return {"op": "incomplete", "why": "window title changed in %s: %r -> %r (no safe undo)"
                % (old[0], old[3], new[3])}
    tb, ta = before["tabs"].get(_wkey(old)), after["tabs"].get(_wkey(new))
    if not tb or not ta:
        return {"op": "incomplete", "why": "browser window changed but its tabs are not readable: %r -> %r"
                % (old[3], new[3])}
    added = [t for t in ta["tabs"] if t not in tb["tabs"]]
    if len(ta["tabs"]) == len(tb["tabs"]) + 1 and len(added) == 1 and ta["selected"] == added[0]:
        return {"op": "close_tab", "window": _wkey(new), "tab": added[0]}
    if len(ta["tabs"]) == len(tb["tabs"]) and ta["selected"] and ta["selected"] not in tb["tabs"]:
        return {"op": "back", "window": _wkey(new), "tab": ta["selected"], "was": tb["selected"]}
    return {"op": "incomplete", "why": "browser tabs changed in a way the layer cannot undo safely"}


def residue(before: dict, now: dict, target_app: str) -> list:
    """What still differs from the before state (empty means fully restored)."""
    d = diff_states(before, now)
    left = []
    for k in ("new_apps", "new_windows", "vanished", "retitled"):
        if d[k]:
            left.append("%s: %s" % (k, json.dumps(d[k], ensure_ascii=False)))
    if d["new_popups"]:
        left.append("new_popups: %s" % json.dumps(d["new_popups"], ensure_ascii=False))
    fb, fa = d["front_before"], d["front_after"]
    if fb and target_app.lower() in fb[0].lower() and (not fa or target_app.lower() not in fa[0].lower()):
        left.append("front: %s" % (fa[0] if fa else None))
    return left


def run_cleanup(steps: list, ops: dict, snap, before: dict, target_app: str) -> dict:
    """Run the steps with ops[op](step) -> (ok, detail). After each step the state is read again.
    The result says what was done and whether the before state is back."""
    done, incomplete = [], [s["why"] for s in steps if s["op"] == "incomplete"]
    for s in steps:
        if s["op"] == "incomplete":
            continue
        fn = ops.get(s["op"])
        if fn is None:
            incomplete.append("no handler for %s" % s["op"])
            continue
        try:
            ok, detail = fn(s)
        except Exception as e:      # a failed step is reported, never retried blindly
            ok, detail = False, "error: %s" % e
        done.append({"step": s, "ok": bool(ok), "detail": detail})
        if not ok:
            incomplete.append("%s failed: %s" % (s["op"], detail))
    left = residue(before, snap(), target_app) if steps else []
    status = "none" if not steps else ("done" if not left and not incomplete else "incomplete")
    return {"cleanup": status, "steps": done, "incomplete": incomplete, "left": left}


ESC = "1:1 1:0"
CTRL_W = "29:1 17:1 17:0 29:0"
ALT_LEFT = "56:1 105:1 105:0 56:0"


def _proc_start_epoch(pid):
    """Start time of a process (epoch seconds), or None. Guards end_process against pid reuse."""
    try:
        with open("/proc/%d/stat" % pid) as f:
            ticks = int(f.read().rsplit(")", 1)[1].split()[19])
        with open("/proc/stat") as f:
            btime = next(int(l.split()[1]) for l in f if l.startswith("btime"))
        import os
        return btime + ticks / os.sysconf("SC_CLK_TCK")
    except Exception:
        return None


def make_ops(snap, key, focus, before, sleep=time.sleep, kill=None, proc_start=_proc_start_epoch,
             wait_s=1.5):
    """Step handlers. snap() reads the state; key(keys) sends raw ydotool keys; focus(app) brings an
    app to the front and returns (ok, detail). Every key goes out only after the front window is
    confirmed to be the one the step names, and is followed by a check that the thing is gone."""
    import os
    import signal
    kill = kill or os.kill

    def front_is(window_key):
        f = snap()["front"]
        return bool(f) and "%s|%s" % (f[1], f[2]) == window_key, f

    def until(cond):
        end = time.monotonic() + wait_s
        while True:
            s = snap()
            if cond(s):
                return True
            if time.monotonic() >= end:
                return False
            sleep(0.15)

    def keys_to(window_key, keys, gone):
        ok, f = front_is(window_key)
        if not ok:
            return False, "front window is %s, not %s; no key sent" % (f, window_key)
        key(keys)
        return (True, "closed") if until(gone) else (False, "still there")

    def esc(step):
        w = step["window"]
        return keys_to(w, ESC, lambda s: not s["popups"].get(w))

    def close_new_window(step):
        w = step["window"]
        gone = lambda s: w not in {"%s|%s" % (x[1], x[3]) for x in s["windows"]}
        ok, detail = keys_to(w, ESC, gone)
        if ok or detail.startswith("front window"):
            return ok, "esc: " + detail
        ok, detail = keys_to(w, CTRL_W, gone)
        return ok, "ctrl+w: " + detail

    def end_process(step):
        pid = step["pid"]
        if pid in {a[1] for a in before["apps"]} or pid <= 1 or pid == os.getpid():
            return False, "pid %s existed before the attempt; not ended" % pid
        started = proc_start(pid)
        if started is None or started < before.get("time", 0) - 1:
            return False, "pid %s did not start during the attempt; not ended" % pid
        kill(pid, signal.SIGTERM)
        gone = lambda s: pid not in {a[1] for a in s["apps"]}
        if until(gone):
            return True, "ended (SIGTERM)"
        kill(pid, signal.SIGKILL)
        return (True, "ended (SIGKILL)") if until(gone) else (False, "still running")

    def refocus(step):
        # after a window or process closes, the compositor hands focus back a moment later
        want = step["app"].lower()
        if until(lambda s: bool(s["front"]) and want in s["front"][0].lower()):
            return True, "already in front"
        return focus(step["app"])

    def close_tab(step):
        return keys_to(step["window"], CTRL_W,
                       lambda s: step["tab"] not in (s["tabs"].get(step["window"]) or {}).get("tabs", []))

    def back(step):
        return keys_to(step["window"], ALT_LEFT, lambda s: any(
            (t or {}).get("selected") == step["was"] for t in s["tabs"].values()))

    return {"esc": esc, "close_new_window": close_new_window, "end_process": end_process,
            "refocus": refocus, "close_tab": close_tab, "back": back}


def log_mistake(entry: dict, path: str = MISTAKES_LOG) -> None:
    import os
    p = os.path.expanduser(path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    row = dict(entry, time=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
