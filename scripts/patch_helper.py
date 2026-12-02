#!/usr/bin/env python3
"""Add the AT-SPI route to the live Muse GUI helper. Idempotent; prints what it changed.

  python3 scripts/patch_helper.py [--helper PATH] [--check]

What it does to the helper (~/.local/lib/muse-gui/muse-gui-helper.py by default):
1. Copies src/aimlayer/a11y.py next to it as aimlayer_a11y.py.
2. Adds three `input` action types, so they pass through the existing gateway route
   /v1/gui/input (and /v1/gui/act_and_screenshot) without touching the root-owned gateway:
     {"type": "a11y_observe", "app": ...}
     {"type": "a11y_act", "action": "press"|"set_text", "ref"|"name"|"name_contains": ...,
      "role", "app", "text", "expect", "timeout_ms", "replace"}
     {"type": "focus_app", "app": ..., "search": ...}
   Results come back in "results". On /v1/gui/input a fallback result carries a 0.5 screenshot.
   Action "type" focuses via AT-SPI, then types ASCII with ydotool and pastes other text.
   Every batch result has a "summary" counting verified and unverified steps.
4. v4: input actions "zoom" and "click_in_zoom" (src/aimlayer/zoom.py, copied as aimlayer_zoom.py);
   raw click/double_click/right_click refuse while ~/.config/muse-gui/strict_clicks exists.
6. v6/marks: zoom returns numbered candidate marks (src/aimlayer/marks.py, copied as
   aimlayer_marks.py); click_in_zoom accepts {"mark": n}.
5. v5: key guard. Raw key/type with "app"/"window" are sent only if that window is active; while
   strict_clicks exists, naming it is required (marker keys 183-186 exempt).
7. v10: input action "do" (src/aimlayer/doit.py, copied as aimlayer_doit.py) with cleanup after
   mistakes (src/aimlayer/cleanup.py, copied as aimlayer_cleanup.py; log in
   ~/.local/state/muse-gui/mistakes.jsonl).
8. v11: clipboard paste works again (wl-copy without pipes), plain `type` refuses instead of
   dropping non-ASCII text, `launch` no longer waits on the launched app's pipes.
9. v12: the pointer is re-homed in the bottom-right corner (single monitor), so an open top-bar
   menu is not switched to the Activities overview before a click.
10. v13: ~/.config/muse-gui/mouse_only switch for mouse-only measured runs (only screenshot,
   zoom, click_in_zoom and marker keys; everything else refused and logged).
11. v14: click_in_zoom rests the pointer on the target before its "before" picture (hover is not a
   reaction), sees small reactions, flags covered targets; zoom gives your_point, shifted and a
   clean image; bigger mark numbers.
12. v16: a click_detail audit line per click_in_zoom (target size, preview reason, miss).
13. v19: the pointer is parked in the bottom-right corner after every click_in_zoom.
14. v20: click_detail carries the AT-SPI read-back; mouse-only runs hide it from the caller.
15. v21: the pointer is parked on the empty top bar. v22: input action zoom_click.
3. Fixes windows_activate false successes: it no longer clicks a window-relative (0,0) bbox as
   screen coordinates, checks the FocusApp return code, and reports whether the window really
   became active ("verified").
Take a rollback copy before running (scripts/helper_backup.sh does that).
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_HELPER = Path.home() / ".local/lib/muse-gui/muse-gui-helper.py"
MARK = "# aimlayer-a11y patch v1"

IMPORT_OLD = "from datetime import datetime, timezone\n"
IMPORT_NEW = IMPORT_OLD + '''
''' + MARK + '''
sys.path.insert(0, str(Path(__file__).resolve().parent))
import aimlayer_a11y  # noqa: E402  (AT-SPI route, copied from the wayland-aim-layer repo)
_A11Y = aimlayer_a11y.A11yRoute()
'''

INPUT_SIG_OLD = '''def do_input(actions: object) -> dict:
    require_enabled()
    require_input_ready()
    if not isinstance(actions, list) or not actions or len(actions) > MAX_ACTIONS:
        raise HelperError(400, "actions must be a non-empty list")
    applied = 0
    for action in actions:
        if not isinstance(action, dict):
            raise HelperError(400, "invalid action")
        kind = action.get("type")
        if kind == "move":'''
INPUT_SIG_NEW = '''def _a11y_action(action: dict, auto_shot: bool) -> dict:
    kind = action["type"]
    try:
        if kind == "a11y_observe":
            res = _A11Y.observe(app=action.get("app"))
        elif kind == "a11y_act":
            res = _A11Y.act({k: v for k, v in action.items() if k not in ("type", "fallback_shot")})
        else:
            app, search = action.get("app"), action.get("search") or action.get("app")
            if not isinstance(app, str) or not app or not isinstance(search, str) or len(search) > 100:
                raise HelperError(400, "focus_app needs app (and optional search) strings")
            res = aimlayer_a11y.focus_app(_A11Y, app, search, type_via_keys_ime_safe,
                                          lambda: ydotool(["key", "28:1", "28:0"]))
    except aimlayer_a11y.A11yError as exc:
        raise HelperError(400, str(exc)) from exc
    ev = {"op": "input", "type": kind, "route": res.get("route"), "reason": res.get("reason"),
          "verified": res.get("verified"), "action": res.get("action"),
          "element": res.get("element"), "app": action.get("app"), "window": res.get("window"),
          "waited_ms": res.get("waited_ms"), "count": res.get("count")}
    audit({k: v for k, v in ev.items() if v is not None})
    if res.get("route") == "fallback" and auto_shot and action.get("fallback_shot", True):
        try:
            res["screenshot"] = do_screenshot(0.5)
        except HelperError as exc:
            res["screenshot_error"] = exc.message
    return res


def do_input(actions: object, auto_shot: bool = True) -> dict:
    require_enabled()
    require_input_ready()
    if not isinstance(actions, list) or not actions or len(actions) > MAX_ACTIONS:
        raise HelperError(400, "actions must be a non-empty list")
    applied = 0
    results = []
    for action in actions:
        if not isinstance(action, dict):
            raise HelperError(400, "invalid action")
        kind = action.get("type")
        if kind in ("a11y_observe", "a11y_act", "focus_app"):
            results.append(_a11y_action(action, auto_shot))
            applied += 1
            if results[-1].get("route") == "fallback":
                break          # do not run later actions blind after a fallback
            continue
        if kind == "move":'''

INPUT_RET_OLD = '''        applied += 1
    return {"applied": applied}
'''
INPUT_RET_NEW = '''        applied += 1
    if results:
        return {"applied": applied, "results": results}
    return {"applied": applied}
'''

ACT_OLD = "    input_result = do_input(actions)\n"
ACT_NEW = "    input_result = do_input(actions, auto_shot=False)\n"

TITLEBAR_OLD = '''            bbox = target.get("bbox_screen")
            if bbox and bbox.get("w", 0) > 0 and bbox.get("h", 0) > 0:'''
TITLEBAR_NEW = '''            bbox = target.get("bbox_screen")
            # GTK4 windows report window-relative extents at (0,0) on Wayland; clicking them as
            # screen coordinates hit the top bar and reported a fake activation.
            if bbox and bbox.get("w", 0) > 0 and bbox.get("h", 0) > 0 and (bbox.get("x") or bbox.get("y")):'''

FOCUSAPP_OLD = '''            try:
                subprocess.run(
                    ["gdbus", "call", "--session", "--dest", "org.gnome.Shell",
                     "--object-path", "/org/gnome/Shell",
                     "--method", "org.gnome.Shell.FocusApp", desk],
                    capture_output=True, text=True, timeout=5,
                )
                activated = True
                method = "FocusApp"
            except Exception:
                pass'''
FOCUSAPP_NEW = '''            try:
                proc = subprocess.run(
                    ["gdbus", "call", "--session", "--dest", "org.gnome.Shell",
                     "--object-path", "/org/gnome/Shell",
                     "--method", "org.gnome.Shell.FocusApp", desk],
                    capture_output=True, text=True, timeout=5,
                )
                if proc.returncode == 0:          # GNOME 50 answers "FocusApp is not allowed"
                    activated = True
                    method = "FocusApp"
            except Exception:
                pass'''

ACTIVATE_RET_OLD = '''    audit({"op": "windows_activate", "id": target["id"], "method": method, "activated": activated})
    return {"activated": activated, "method": method, "window": target}'''
ACTIVATE_RET_NEW = '''    verified = False
    if activated:
        deadline = time.time() + 1.5
        while time.time() < deadline and not verified:
            found = aimlayer_a11y.find_active_window(_A11Y.be, target.get("app"))
            verified = bool(found and (not target.get("title") or found[2] == target.get("title")))
            if not verified:
                time.sleep(0.15)
    audit({"op": "windows_activate", "id": target["id"], "method": method, "activated": activated,
           "verified": verified})
    out = {"activated": activated, "method": method, "window": target, "verified": verified}
    if not verified:
        out["hint"] = "window did not become active; use input action focus_app"
    return out'''

ROUTE_V1 = "_A11Y = aimlayer_a11y.A11yRoute()\n"
ROUTE_V2 = """def _a11y_type(text):
    try:
        type_via_paste(text)
    except Exception:
        type_via_keys_ime_safe(text)


_A11Y = aimlayer_a11y.A11yRoute(keys={
    "type": lambda t: _a11y_type(t),
    "enter": lambda: ydotool(["key", "28:1", "28:0"]),
    "clear": lambda: (ydotool(["key", *keys_to_ydotool("ctrl+a")]), ydotool(["key", "14:1", "14:0"])),
})  # aimlayer-a11y patch v2: keyboard for action "type"
"""

# v3 (2026-11-21): non-ASCII text is pasted (the old paste blocked on wl-copy's pipes and always
# fell back to ydotool, which drops accents); the clipboard is restored after the text arrived.
ROUTE_V3 = """_A11Y = aimlayer_a11y.A11yRoute(keys={
    "type": lambda t, arrived: aimlayer_a11y.type_text(
        t, type_via_keys_ime_safe, lambda: ydotool(["key", *keys_to_ydotool("ctrl+v")]), arrived),
    "enter": lambda: ydotool(["key", "28:1", "28:0"]),
    "clear": lambda: (ydotool(["key", *keys_to_ydotool("ctrl+a")]), ydotool(["key", "14:1", "14:0"])),
})  # aimlayer-a11y patch v3: keyboard and paste for action "type"
"""

AUDIT_OLD = '''          "waited_ms": res.get("waited_ms"), "count": res.get("count")}
'''
AUDIT_NEW = '''          "waited_ms": res.get("waited_ms"), "count": res.get("count"),
          "enter": res.get("enter"), "after_enter": (res.get("after_enter") or {}).get("verified"),
          "expect_met": res.get("expect_met")}
'''

SUMMARY_OLD = '''    if results:
        return {"applied": applied, "results": results}
'''
SUMMARY_NEW = '''    if results:
        return {"applied": applied, "results": results, "summary": aimlayer_a11y.summarize(results)}
'''

# v4 (2026-11-21): screenshot fallback in two calls, zoom and click_in_zoom (aimlayer_zoom.py), and a
# switch file that makes raw clicks refuse so measured runs must go through zoom.
ROUTE_V4 = ROUTE_V3 + """
import aimlayer_zoom  # noqa: E402  (zoom + click_in_zoom, copied from the wayland-aim-layer repo)
STRICT_CLICKS = Path.home() / ".config/muse-gui/strict_clicks"


def _zoom_capture():
    with tempfile.NamedTemporaryFile(prefix="muse-zoom-", suffix=".png", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        try:
            screenshot_shell(path)
        except HelperError:
            screenshot_portal(path)
        return path.read_bytes()
    finally:
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def _zoom_click(px, py, button):
    lx, ly, _lw, _lh, scale = get_primary_logical_geometry()
    scale = scale if scale > 0 else 1.0
    ydotool_move_abs(int(round(px / scale + lx)), int(round(py / scale + ly)), smooth=True)
    if button == "double":
        ydotool(["click", "--repeat", "2", "--next-delay", "50", "0xC0"])
    else:
        ydotool(["click", "0xC1" if button == "right" else "0xC0"])


def _zoom_signature():
    try:
        found = aimlayer_a11y.find_active_window(_A11Y.be)
        if not found:
            return None
        snap = aimlayer_a11y.take_snapshot(_A11Y.be, 0, found[0], found[1], found[2])
        return frozenset(["window " + found[2]] + [aimlayer_a11y.node_line(n, with_ref=False)
                                                   for n in snap.nodes])
    except Exception:
        return None


_ZOOM = aimlayer_zoom.ZoomRoute(capture=_zoom_capture, click=_zoom_click, signature=_zoom_signature)
"""

KINDS_OLD = '''        if kind in ("a11y_observe", "a11y_act", "focus_app"):
            results.append(_a11y_action(action, auto_shot))
            applied += 1
            if results[-1].get("route") == "fallback":
'''
KINDS_NEW = '''        if kind in ("a11y_observe", "a11y_act", "focus_app", "zoom", "click_in_zoom"):
            results.append(_a11y_action(action, auto_shot))
            applied += 1
            if results[-1].get("route") in ("fallback", "refused"):
'''

DISPATCH_OLD = '''        if kind == "a11y_observe":
            res = _A11Y.observe(app=action.get("app"))
'''
DISPATCH_NEW = '''        if kind == "zoom":
            check_screenshot_rate()
            res = _ZOOM.zoom({k: v for k, v in action.items() if k != "type"})
        elif kind == "click_in_zoom":
            res = _ZOOM.click_in_zoom({k: v for k, v in action.items() if k != "type"})
        elif kind == "a11y_observe":
            res = _A11Y.observe(app=action.get("app"))
'''

EXCEPT_OLD = '''    except aimlayer_a11y.A11yError as exc:
        raise HelperError(400, str(exc)) from exc
'''
EXCEPT_NEW = '''    except (aimlayer_a11y.A11yError, aimlayer_zoom.ZoomError) as exc:
        raise HelperError(400, str(exc)) from exc
'''

AUDIT_V4_OLD = '''          "expect_met": res.get("expect_met")}
'''
AUDIT_V4_NEW = '''          "expect_met": res.get("expect_met"), "zoom": res.get("zoom"), "clicked": res.get("clicked"),
          "changed": res.get("changed"), "change_seen_in": res.get("change_seen_in"),
          "region": res.get("region") if kind == "zoom" else None}
'''

STRICT_OLD = '''        elif kind == "click":
            button = int(action.get("button", 0)) & 0x0F
'''
STRICT_NEW = '''        elif kind in ("click", "double_click", "right_click") and STRICT_CLICKS.is_file():
            audit({"op": "input", "type": kind, "route": "refused", "reason": "strict_clicks"})
            raise HelperError(409, "raw clicks are off for this run (strict_clicks): use zoom, then "
                                   "click_in_zoom")
        elif kind == "click":
            button = int(action.get("button", 0)) & 0x0F
'''

# v5 (2026-11-21): key guard. Raw key/type actions may name the window that should get them
# ("app", "window"); the helper checks the active window first and refuses on a mismatch. While
# strict_clicks is on, naming the window is required. Marker keys are exempt.
KEYGUARD_OLD = KINDS_NEW
KEYGUARD_NEW = '''        if kind in ("key", "type"):
            _key_guard(action)
''' + KINDS_NEW

ROUTE_V5 = ROUTE_V4 + """
MARKER_KEYS = {"%d:1 %d:0" % (c, c) for c in (183, 184, 185, 186)}


def _key_guard(action):
    if action.get("type") == "key" and str(action.get("keys", "")).strip() in MARKER_KEYS:
        return
    want_app, want_win = action.get("app"), action.get("window")
    if want_app is None and want_win is None:
        if STRICT_CLICKS.is_file():
            audit({"op": "input", "type": action.get("type"), "route": "refused",
                   "reason": "key_target_missing"})
            raise HelperError(409, 'keys need "app" or "window" during this run: name the '
                                   'window that should receive them')
        return
    ok, seen = aimlayer_a11y.window_matches(_A11Y.be, want_app, want_win)
    if not ok:
        audit({"op": "input", "type": action.get("type"), "route": "refused",
               "reason": "wrong_window", "want_app": want_app, "want_window": want_win,
               "active_app": seen.get("app"), "active_window": seen.get("window")})
        raise HelperError(409, "keys not sent: the active window is %r (%s), not the one named"
                               % (seen.get("window"), seen.get("app")))
"""

# v6 (2026-11-21, after run G): the zoom signature carries the app name so click_in_zoom can warn
# when focus jumps to another app; under strict_clicks keys must name the app (a window title alone
# matched the wrong window in run G); accepted keys are logged with their target; text actions log
# the read-back length.
SIG_OLD = '''        return frozenset(["window " + found[2]] + [aimlayer_a11y.node_line(n, with_ref=False)
                                                   for n in snap.nodes])'''
SIG_NEW = '''        return frozenset(["app " + found[0], "window " + found[2]] +
                         [aimlayer_a11y.node_line(n, with_ref=False) for n in snap.nodes])'''

GUARD_STRICT_OLD = '''    want_app, want_win = action.get("app"), action.get("window")
    if want_app is None and want_win is None:
        if STRICT_CLICKS.is_file():'''
GUARD_STRICT_NEW = '''    want_app, want_win = action.get("app"), action.get("window")
    if want_app is None:
        if STRICT_CLICKS.is_file():'''
GUARD_MSG_OLD = '''            raise HelperError(409, 'keys need "app" or "window" during this run: name the '
                                   'window that should receive them')
        return'''
GUARD_MSG_NEW = '''            raise HelperError(409, 'keys need "app" during this run (a window title alone is '
                                   'not enough): name the app that should receive them')
        if want_win is None:
            return'''
GUARD_OK_OLD = '''        raise HelperError(409, "keys not sent: the active window is %r (%s), not the one named"
                               % (seen.get("window"), seen.get("app")))
'''
GUARD_OK_NEW = GUARD_OK_OLD + '''    audit({"op": "input", "type": "key_guard", "route": "ok", "want_app": want_app,
           "want_window": want_win, "active_app": seen.get("app"), "active_window": seen.get("window")})
'''

OBS_OLD = '''          "region": res.get("region") if kind == "zoom" else None}
'''
OBS_NEW = '''          "region": res.get("region") if kind == "zoom" else None,
          "window_after": (res.get("window_after") or {}).get("app") if kind == "click_in_zoom" else None,
          "focus_moved": res.get("focus_moved_to_other_app"),
          "expected_len": len(action["text"]) if isinstance(action.get("text"), str) else None,
          "observed_len": len(res["observed"]["text"]) if isinstance(res.get("observed"), dict)
          and isinstance(res["observed"].get("text"), str) else None}
'''

# v7 (2026-11-22): the zoom signature lists all top-level windows, so click_in_zoom can tell a
# window raised from behind (a miss) from a dialog that just opened (a reaction).
SIG7_OLD = SIG_NEW
SIG7_NEW = '''        tops = []
        for a in _A11Y.be.apps():
            an = _A11Y.be.name(a)
            if an == "gnome-shell":
                continue
            for w in _A11Y.be.children(a):
                if "showing" in _A11Y.be.states(w):
                    tops.append("toplevel %s|%s" % (an, _A11Y.be.name(w)))
        return frozenset(["app " + found[0], "window " + found[2]] + tops +
                         [aimlayer_a11y.node_line(n, with_ref=False) for n in snap.nodes])'''

# v8 (2026-11-22): a Space key for focus-only buttons pressed with key="space".
ROUTE8_OLD = '''    "enter": lambda: ydotool(["key", "28:1", "28:0"]),
    "clear": '''
ROUTE8_NEW = '''    "enter": lambda: ydotool(["key", "28:1", "28:0"]),
    "space": lambda: ydotool(["key", "57:1", "57:0"]),
    "clear": '''

# v9 (2026-11-22): before every zoom click the pointer is re-homed to the corner and moved in one
# relative step (smooth moves of many small steps drifted up to 10 px in fx-zoom-kiro-20261122a).
ZCLICK_OLD = '''    ydotool_move_abs(int(round(px / scale + lx)), int(round(py / scale + ly)), smooth=True)'''
ZCLICK_NEW = '''    ensure_pointer_synced(True)
    ydotool_move_abs(int(round(px / scale + lx)), int(round(py / scale + ly)), smooth=False)'''
ZROUTE_OLD = '''_ZOOM = aimlayer_zoom.ZoomRoute(capture=_zoom_capture, click=_zoom_click, signature=_zoom_signature)'''
ZROUTE_NEW = '''_ZOOM = aimlayer_zoom.ZoomRoute(capture=_zoom_capture, click=_zoom_click, signature=_zoom_signature,
                                resyncs=True)'''

# v10 (2026-11-22, Gate 2): input action "do" (src/aimlayer/doit.py) with cleanup after mistakes
# (src/aimlayer/cleanup.py); both copied next to the helper.
V10_OLD = """_ZOOM = aimlayer_zoom.ZoomRoute(capture=_zoom_capture, click=_zoom_click, signature=_zoom_signature,
                                resyncs=True)
"""
V10_NEW = V10_OLD + """
import aimlayer_cleanup  # noqa: E402  (Gate 2 cleanup, copied from the wayland-aim-layer repo)
import aimlayer_doit  # noqa: E402


def _do_snap():
    return aimlayer_cleanup.snapshot_state(_A11Y.be)


def _do_focus(app, search):
    r = aimlayer_a11y.focus_app(_A11Y, app, search, type_via_keys_ime_safe,
                                lambda: ydotool(["key", "28:1", "28:0"]))
    return r.get("verified") == "atspi_state", r.get("verified") if r.get("verified") == "atspi_state" \\
        else (r.get("reason") or "not focused")


def _do_ops(before, req):
    return aimlayer_cleanup.make_ops(_do_snap, lambda keys: ydotool(["key"] + keys.split()),
                                     lambda app: _do_focus(app, req.get("search") or app), before)


_DO = aimlayer_doit.DoRoute(_A11Y, _ZOOM, _do_snap, aimlayer_cleanup.plan_cleanup,
                            aimlayer_cleanup.run_cleanup, _do_ops, _do_focus,
                            log=aimlayer_cleanup.log_mistake)
"""
V10_KINDS_OLD = """        if kind in ("a11y_observe", "a11y_act", "focus_app", "zoom", "click_in_zoom"):
            results.append(_a11y_action(action, auto_shot))
            applied += 1
            if results[-1].get("route") in ("fallback", "refused"):
"""
V10_KINDS_NEW = """        if kind in ("a11y_observe", "a11y_act", "focus_app", "zoom", "click_in_zoom", "do"):
            results.append(_a11y_action(action, auto_shot))
            applied += 1
            if results[-1].get("route") in ("fallback", "refused") or \\
                    results[-1].get("result") not in (None, "done"):
"""
V10_DISPATCH_OLD = """        if kind == "zoom":
            check_screenshot_rate()
"""
V10_DISPATCH_NEW = """        if kind == "do":
            res = _DO.do({k: v for k, v in action.items() if k != "type"})
        elif kind == "zoom":
            check_screenshot_rate()
"""
V10_EXCEPT_OLD = """    except (aimlayer_a11y.A11yError, aimlayer_zoom.ZoomError) as exc:
"""
V10_EXCEPT_NEW = """    except (aimlayer_a11y.A11yError, aimlayer_zoom.ZoomError, aimlayer_doit.DoError) as exc:
"""
V10_AUDIT_OLD = """    audit({k: v for k, v in ev.items() if v is not None})
    if res.get("route") == "fallback" and auto_shot"""
V10_AUDIT_NEW = """    audit({k: v for k, v in ev.items() if v is not None})
    if kind == "do":
        audit({"op": "input", "type": "do_detail", "result": res.get("result"),
               "route": res.get("route"), "reason": res.get("reason"),
               "routes": [t.get("route") + ":" + t.get("outcome", "") for t in res.get("routes_tried", [])],
               "attempts_used": res.get("attempts_used"), "clicked": res.get("clicked"),
               "cleanup": (res.get("cleanup") or {}).get("cleanup"),
               "refocused_first": bool(res.get("refocused_first"))})
    if res.get("route") == "fallback" and auto_shot"""

# v11 (2026-11-23): wl-copy kept the captured pipes open (it forks to serve the clipboard), so
# every paste timed out and plain `type` fell back to keys, which drop Chinese (probe: "苹果香蕉"
# typed as ""). gtk-launch had the same pipe problem with VLC (launch reported an error after 15 s
# although VLC had opened).
V11_WL_OLD = """    proc = subprocess.run(["wl-copy", "--", text], capture_output=True, text=True, timeout=1.5)
    if proc.returncode != 0:
        raise HelperError(503, f"wl-copy failed: {(proc.stderr or '')[:160]}")
"""
V11_WL_NEW = """    # aimlayer v11: no pipes; the forked wl-copy would hold them open until the next copy
    proc = subprocess.run(["wl-copy", "--", text], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, timeout=3)
    if proc.returncode != 0:
        raise HelperError(503, f"wl-copy failed (exit {proc.returncode})")
"""
V11_PASTE_OLD = """        ydotool(["key", *keys_to_ydotool(paste_keys)])
        time.sleep(0.08)
    finally:"""
V11_PASTE_NEW = """        ydotool(["key", *keys_to_ydotool(paste_keys)])
        time.sleep(0.5)        # aimlayer v11: the app reads the clipboard after the key; restoring sooner races it
    finally:"""
V11_FALLBACK_OLD = """                    if method == "paste":
                        raise
                    type_via_keys_ime_safe(text)"""
V11_FALLBACK_NEW = """                    if method == "paste":
                        raise
                    if any(ord(c) > 126 for c in text):
                        # aimlayer v11: keys cannot type this text; refuse instead of typing a part
                        raise HelperError(503, "paste failed and keys cannot type non-ASCII text; "
                                               "nothing typed (%s)" % paste_exc)
                    type_via_keys_ime_safe(text)"""
V11_LAUNCH_OLD = """    proc = subprocess.run(["gtk-launch", base], capture_output=True, text=True, timeout=15)"""
V11_LAUNCH_NEW = """    # aimlayer v11: no pipes, own session; the launched app inherited them and run() waited 15 s
    proc = subprocess.run(["gtk-launch", base], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, start_new_session=True, timeout=15)"""
V11_GIO_OLD = """        proc = subprocess.run(["gio", "launch", str(path)], capture_output=True, text=True, timeout=15)"""
V11_GIO_NEW = """        proc = subprocess.run(["gio", "launch", str(path)], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              start_new_session=True, timeout=15)"""

# v12 (2026-11-23): the pointer was re-homed in the top-left corner before every click. With a
# top-bar menu open (Quick Settings), GNOME switches menus on hover, so the pointer resting on
# the Activities button opened the overview and the click landed there (reproduced twice). With a
# single monitor the pointer is re-homed in the bottom-right corner instead, where the top bar is not.
V12_SYNC_OLD = """        for _ in range(3):
            try:
                ydotool(["mousemove", "--", "-6000", "-6000"], timeout=5.0)
            except Exception:
                break
        time.sleep(0.05)
        _POINTER_SYNC["x"] = 0
        _POINTER_SYNC["y"] = 0
        _POINTER_SYNC["at"] = time.monotonic()"""
V12_SYNC_NEW = """        corner = _home_corner()      # aimlayer v12: away from the top bar
        step = "6000" if corner else "-6000"
        for _ in range(3):
            try:
                ydotool(["mousemove", "--", step, step], timeout=5.0)
            except Exception:
                break
        time.sleep(0.05)
        _POINTER_SYNC["x"] = corner[0] if corner else 0
        _POINTER_SYNC["y"] = corner[1] if corner else 0
        _POINTER_SYNC["at"] = time.monotonic()


def _home_corner():
    \"\"\"(x, y) of the bottom-right logical pixel when exactly one monitor is on, else None
    (then the top-left corner is used as before).\"\"\"
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        proxy = Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.NONE, None,
                                       "org.gnome.Mutter.DisplayConfig",
                                       "/org/gnome/Mutter/DisplayConfig",
                                       "org.gnome.Mutter.DisplayConfig", None)
        res = proxy.call_sync("GetCurrentState", None, Gio.DBusCallFlags.NONE, 5000, None)
        _serial, _monitors, logical, _props = res.unpack()
        if len(logical) != 1:
            return None
        lx, ly, lw, lh, _scale = get_primary_logical_geometry()
        return int(lx + lw - 1), int(ly + lh - 1)
    except Exception:
        return None"""

# v13 (2026-11-23): mouse-only measured runs. While ~/.config/muse-gui/mouse_only exists, only
# screenshots, zoom, click_in_zoom and the marker keys are allowed; keyboard, typing, raw pointer
# actions and every AT-SPI read or action are refused and logged. Off unless the file exists.
V13_FLAG_OLD = """STRICT_CLICKS = Path.home() / ".config/muse-gui/strict_clicks"
"""
V13_FLAG_NEW = """STRICT_CLICKS = Path.home() / ".config/muse-gui/strict_clicks"
MOUSE_ONLY = Path.home() / ".config/muse-gui/mouse_only"   # aimlayer v13
"""
V13_INPUT_OLD = """        kind = action.get("type")
        if kind in ("key", "type"):
            _key_guard(action)
"""
V13_INPUT_NEW = """        kind = action.get("type")
        if MOUSE_ONLY.is_file() and not (kind in ("zoom", "click_in_zoom") or (
                kind == "key" and str(action.get("keys", "")).strip() in MARKER_KEYS)):
            audit({"op": "input", "type": kind, "route": "refused", "reason": "mouse_only"})
            raise HelperError(409, "this run is mouse only: use a screenshot, zoom and "
                                   "click_in_zoom (marker keys are allowed); %r is refused" % kind)
        if kind in ("key", "type"):
            _key_guard(action)
"""
V13_TREE_OLD = """            results.append(_a11y_action(action, auto_shot))
            applied += 1
"""
V13_TREE_NEW = """            results.append(_a11y_action(action, auto_shot))
            if MOUSE_ONLY.is_file():
                results[-1].pop("tree_diff", None)     # aimlayer v13: no control names leak out
            applied += 1
"""
V13_OPS_OLD = """            op = request.get("op")
            if op == "screenshot":"""
V13_OPS_NEW = """            op = request.get("op")
            if MOUSE_ONLY.is_file() and op in ("a11y", "windows", "windows_activate", "launch",
                                               "find", "click_element"):
                audit({"op": op, "route": "refused", "reason": "mouse_only"})
                raise HelperError(409, "this run is mouse only: %s is refused" % op)
            if op == "screenshot":"""

# v14 (2026-11-23): the pointer goes to the target before click_in_zoom's "before" picture, so a
# hover highlight is not taken for the click's reaction; the click itself then does not re-home.
V14_CLICK_OLD = """def _zoom_click(px, py, button):
    lx, ly, _lw, _lh, scale = get_primary_logical_geometry()
    scale = scale if scale > 0 else 1.0
    ensure_pointer_synced(True)
    ydotool_move_abs(int(round(px / scale + lx)), int(round(py / scale + ly)), smooth=False)
"""
V14_CLICK_NEW = """_ZOOM_AT = {}


def _zoom_move(px, py):
    # aimlayer v14: re-home, then rest the pointer on the target
    lx, ly, _lw, _lh, scale = get_primary_logical_geometry()
    scale = scale if scale > 0 else 1.0
    ensure_pointer_synced(True)
    ydotool_move_abs(int(round(px / scale + lx)), int(round(py / scale + ly)), smooth=False)
    _ZOOM_AT["at"] = (px, py)


def _zoom_click(px, py, button):
    lx, ly, _lw, _lh, scale = get_primary_logical_geometry()
    scale = scale if scale > 0 else 1.0
    if _ZOOM_AT.pop("at", None) != (px, py):
        ensure_pointer_synced(True)
        ydotool_move_abs(int(round(px / scale + lx)), int(round(py / scale + ly)), smooth=False)
"""
V14_ROUTE_OLD = """_ZOOM = aimlayer_zoom.ZoomRoute(capture=_zoom_capture, click=_zoom_click, signature=_zoom_signature,
                                resyncs=True)"""
V14_ROUTE_NEW = """_ZOOM = aimlayer_zoom.ZoomRoute(capture=_zoom_capture, click=_zoom_click, signature=_zoom_signature,
                                resyncs=True, move=_zoom_move)"""

# v16 (2026-11-24): one more audit line per click_in_zoom with the target's mark size, so click
# statistics can be split by target size (Gate 5 could not be).
V16_AUDIT_OLD = """    audit({k: v for k, v in ev.items() if v is not None})
    if kind == "do":"""
V16_AUDIT_NEW = """    audit({k: v for k, v in ev.items() if v is not None})
    if kind == "click_in_zoom":                  # aimlayer v16
        audit({"op": "input", "type": "click_detail", "result": res.get("result"),
               "reason": res.get("reason"), "target_box": res.get("target_box"),
               "mark": res.get("mark"), "confirmed": res.get("confirmed"),
               "counted_as_miss": res.get("counted_as_miss"), "clicked": res.get("clicked"),
               "would_click": res.get("would_click"), "zoom": res.get("zoom")})
    if kind == "do":"""

# v19 (2026-11-24): after every click_in_zoom the pointer goes back to the bottom-right corner, so
# its tooltip does not cover the next target; click_detail records whether a shot came along.
V19_ROUTE_OLD = V14_ROUTE_NEW
V19_ROUTE_NEW = """def _zoom_park():
    # aimlayer v19: pointer out of the way after the click (tooltips covered targets)
    _ZOOM_AT.pop("at", None)
    ensure_pointer_synced(True)


_ZOOM = aimlayer_zoom.ZoomRoute(capture=_zoom_capture, click=_zoom_click, signature=_zoom_signature,
                                resyncs=True, move=_zoom_move, park=_zoom_park)"""
V19_AUDIT_OLD = """               "would_click": res.get("would_click"), "zoom": res.get("zoom")})"""
V19_AUDIT_NEW = """               "would_click": res.get("would_click"), "zoom": res.get("zoom"),
               "shot": bool(res.get("shot"))})"""

# v20 (2026-11-24): click_in_zoom's AT-SPI read-back (which control became focused, selected or
# checked; matched against the "target" label the controller names) goes into click_detail, so
# measured runs get a true hit rate. Mouse-only runs keep it out of the caller's answer.
V20_AUDIT_OLD = V19_AUDIT_NEW
V20_AUDIT_NEW = """               "would_click": res.get("would_click"), "zoom": res.get("zoom"),
               "shot": bool(res.get("shot")), "readback": res.get("readback")})"""
V20_HIDE_OLD = V13_TREE_NEW
V20_HIDE_NEW = """            results.append(_a11y_action(action, auto_shot))
            if MOUSE_ONLY.is_file():
                results[-1].pop("tree_diff", None)     # aimlayer v13: no control names leak out
                results[-1].pop("readback", None)      # aimlayer v20: same for the click read-back
            applied += 1
"""

# v21 (2026-11-24): park on an empty spot of the top bar, not in the bottom-right corner: Chrome
# showed a "Bot status" tooltip for the page element under the corner.
V21_PARK_OLD = """def _zoom_park():
    # aimlayer v19: pointer out of the way after the click (tooltips covered targets)
    _ZOOM_AT.pop("at", None)
    ensure_pointer_synced(True)
"""
V21_PARK_NEW = """def _zoom_park():
    # aimlayer v19/v21: pointer out of the way after the click (tooltips covered targets), on the
    # empty top bar between the clock and the status icons, where hovering shows nothing
    _ZOOM_AT.pop("at", None)
    ensure_pointer_synced(True)
    lx, ly, lw, _lh, _scale = get_primary_logical_geometry()
    ydotool_move_abs(int(lx + lw * 0.72), int(ly + 2), smooth=False)
"""

# v22 (2026-11-24): input action "zoom_click": zoom and, when the point is inside a box that needs
# no preview, click it in the same call (one round trip per click instead of two or three).
V22_DISPATCH_OLD = """        elif kind == "click_in_zoom":"""
V22_DISPATCH_NEW = """        elif kind == "zoom_click":                  # aimlayer v22
            check_screenshot_rate()
            res = _ZOOM.zoom_click({k: v for k, v in action.items() if k != "type"})
        elif kind == "click_in_zoom":"""
V22_REGION_OLD = """"region": res.get("region") if kind == "zoom" else None,"""
V22_REGION_NEW = """"region": (res.get("region") or res.get("zoom_region")) if kind in ("zoom", "zoom_click") else None,"""
V22_WIN_OLD = """if kind == "click_in_zoom" else None,"""
V22_WIN_NEW = """if kind in ("click_in_zoom", "zoom_click") else None,"""
V22_DETAIL_OLD = """    if kind == "click_in_zoom":                  # aimlayer v16"""
V22_DETAIL_NEW = """    if kind in ("click_in_zoom", "zoom_click") and res.get("result") != "zoom_only":   # aimlayer v16/v22"""
V22_MOUSE_OLD = """kind in ("zoom", "click_in_zoom") or ("""
V22_MOUSE_NEW = """kind in ("zoom", "click_in_zoom", "zoom_click") or ("""
V22_KINDS_OLD = """"focus_app", "zoom", "click_in_zoom", "do"):"""
V22_KINDS_NEW = """"focus_app", "zoom", "click_in_zoom", "zoom_click", "do"):"""

# v24 (2026-11-25, after Gate 7): an open GNOME Shell menu is closed with Escape before a click meant
# for an app window (the first click used to close only the menu); the click detail records it.
V24_ROUTE_OLD = """_ZOOM = aimlayer_zoom.ZoomRoute(capture=_zoom_capture, click=_zoom_click, signature=_zoom_signature,
                                resyncs=True, move=_zoom_move, park=_zoom_park)"""
V24_ROUTE_NEW = """def _zoom_shell_menu():
    # aimlayer v24: True while a Shell menu holds the grab (read-only AT-SPI state)
    try:
        return aimlayer_a11y.shell_menu_open(_A11Y.be)
    except Exception:
        return None


def _zoom_close_shell_menu():
    # aimlayer v24: Escape goes to the Shell while its menu holds the grab; then check it closed
    if not _zoom_shell_menu():
        return True
    ydotool(["key", "1:1", "1:0"])
    for _ in range(10):
        time.sleep(0.1)
        if _zoom_shell_menu() is False:
            return True
    return False


_ZOOM = aimlayer_zoom.ZoomRoute(capture=_zoom_capture, click=_zoom_click, signature=_zoom_signature,
                                resyncs=True, move=_zoom_move, park=_zoom_park,
                                shell_menu=_zoom_shell_menu, close_shell_menu=_zoom_close_shell_menu)"""
V24_AUDIT_OLD = """               "shot": bool(res.get("shot")), "readback": res.get("readback")})"""
V24_AUDIT_NEW = """               "shot": bool(res.get("shot")), "readback": res.get("readback"),
               "snap": res.get("snap"), "shell_menu": res.get("shell_menu")})"""


# v25 (2026-11-26): input action "claim", the end-of-task report with evidence (src/aimlayer/claim.py,
# copied as aimlayer_claim.py). A done claim needs a zoom or click shot taken after the last click;
# the evidence images are saved under ~/.local/state/muse-gui/claims/. Allowed in mouse-only runs.
V25_IMPORT_OLD = """import aimlayer_doit  # noqa: E402
"""
V25_IMPORT_NEW = """import aimlayer_doit  # noqa: E402
import aimlayer_claim  # noqa: E402  (aimlayer v25: claim with evidence)

CLAIMS_DIR = Path.home() / ".local/state/muse-gui/claims"


def _claim_save(png, task, ref):
    # aimlayer v25: keep the evidence image a claim names
    import re as _re
    CLAIMS_DIR.mkdir(parents=True, exist_ok=True)
    name = "%s-%s-%s.png" % (time.strftime("%Y%m%d-%H%M%S"), _re.sub(r"[^A-Za-z0-9_.-]", "_", task)[:40], ref)
    path = CLAIMS_DIR / name
    path.write_bytes(png)
    return str(path)
"""
V25_DISPATCH_OLD = """        elif kind == "zoom_click":                  # aimlayer v22"""
V25_DISPATCH_NEW = """        elif kind == "claim":                       # aimlayer v25
            res = aimlayer_claim.claim(_ZOOM, {k: v for k, v in action.items() if k != "type"},
                                       save=_claim_save)
        elif kind == "zoom_click":                  # aimlayer v22"""
V25_EXCEPT_OLD = """    except (aimlayer_a11y.A11yError, aimlayer_zoom.ZoomError, aimlayer_doit.DoError) as exc:"""
V25_EXCEPT_NEW = """    except (aimlayer_a11y.A11yError, aimlayer_zoom.ZoomError, aimlayer_doit.DoError,
            aimlayer_claim.ClaimError) as exc:"""
V25_MOUSE_OLD = V22_MOUSE_NEW
V25_MOUSE_NEW = """kind in ("zoom", "click_in_zoom", "zoom_click", "claim") or ("""
V25_KINDS_OLD = V22_KINDS_NEW
V25_KINDS_NEW = """"focus_app", "zoom", "click_in_zoom", "zoom_click", "do", "claim"):"""
V25_AUDIT_OLD = V24_AUDIT_NEW + """
    if kind == "do":"""
V25_AUDIT_NEW = V24_AUDIT_NEW + """
    if kind == "claim":                          # aimlayer v25
        audit({"op": "input", "type": "claim_detail", "recorded": res.get("recorded"),
               "reason": res.get("reason"), "task": res.get("task"), "status": res.get("status"),
               "evidence": res.get("evidence"), "limitation": res.get("limitation")})
    if kind == "do":"""


# v26 (2026-11-26): input actions "click_series" (several clicks from one screenshot, stopping at the
# first doubt) and "guide" (a short how-to for a new controller, src/aimlayer/guide.py copied as
# aimlayer_guide.py). An unknown action type now points to the guide.
V26_IMPORT_OLD = V25_IMPORT_NEW.split("\n")[1] + "\n"
V26_IMPORT_NEW = V26_IMPORT_OLD + "import aimlayer_guide  # noqa: E402  (aimlayer v26: how-to for controllers)\n"
V26_DISPATCH_OLD = """        elif kind == "claim":                       # aimlayer v25"""
V26_DISPATCH_NEW = """        elif kind == "click_series":                # aimlayer v26
            check_screenshot_rate()
            res = _ZOOM.click_series({k: v for k, v in action.items() if k != "type"})
        elif kind == "guide":                       # aimlayer v26
            res = aimlayer_guide.guide({k: v for k, v in action.items() if k != "type"})
        elif kind == "claim":                       # aimlayer v25"""
V26_MOUSE_OLD = V25_MOUSE_NEW
V26_MOUSE_NEW = """kind in ("zoom", "click_in_zoom", "zoom_click", "claim", "click_series", "guide") or ("""
V26_KINDS_OLD = V25_KINDS_NEW
V26_KINDS_NEW = """"focus_app", "zoom", "click_in_zoom", "zoom_click", "do", "claim", "click_series", "guide"):"""
V26_AUDIT_OLD = """    if kind == "claim":                          # aimlayer v25"""
V26_AUDIT_NEW = """    if kind == "click_series":                   # aimlayer v26
        audit({"op": "input", "type": "series_detail", "steps_total": res.get("steps_total"),
               "steps_done": res.get("steps_done"), "stopped_at": res.get("stopped_at"),
               "stop_reason": res.get("stop_reason"),
               "steps": [{k: st.get(k) for k in ("step", "target", "result", "clicked", "mark",
                                                  "target_box", "changed", "counted_as_miss",
                                                  "stopped", "reason")}
                         for st in res.get("steps") or []]})
    if kind == "claim":                          # aimlayer v25"""
V26_UNKNOWN_OLD = """            raise HelperError(400, f"unknown action type: {kind}")"""
V26_UNKNOWN_NEW = """            raise HelperError(400, f"unknown action type: {kind}; send {{'type': 'guide'}} "
                                   "for the actions HAND offers")"""


# v27 (2026-11-26, after the first code review): claim refused in a batch with actions; every acting
# path notes itself to the zoom route (claim freshness, pointer no longer parked); per-click
# click_detail lines for click_series; Escape to a Shell menu never in mouse-only runs, only when the
# state was read, and audited as a key.
V27_CLOSE_OLD = """def _zoom_close_shell_menu():
    # aimlayer v24: Escape goes to the Shell while its menu holds the grab; then check it closed
    if not _zoom_shell_menu():
        return True
    ydotool(["key", "1:1", "1:0"])"""
V27_CLOSE_NEW = """def _zoom_close_shell_menu():
    # aimlayer v24/v27: Escape goes to the Shell while its menu holds the grab; then check it closed.
    # None: not done (mouse-only run, or the menu state could not be read just before the key)
    if MOUSE_ONLY.is_file():
        return None
    state = _zoom_shell_menu()
    if state is None:
        return None
    if not state:
        return True
    ydotool(["key", "1:1", "1:0"])
    audit({"op": "input", "type": "key", "keys": "1:1 1:0", "by": "helper", "why": "close Shell menu"})"""
V27_LOOP_OLD = """    results = []
    for action in actions:
        if not isinstance(action, dict):
            raise HelperError(400, "invalid action")
        kind = action.get("type")
"""
V27_LOOP_NEW = """    results = []
    acted_in_batch = False                       # aimlayer v27
    for action in actions:
        if not isinstance(action, dict):
            raise HelperError(400, "invalid action")
        kind = action.get("type")
        if kind == "claim" and acted_in_batch:   # aimlayer v27: evidence must be seen before a claim
            audit({"op": "input", "type": "claim_detail", "recorded": False,
                   "reason": "claim_with_actions", "task": action.get("task")})
            results.append({"op": "claim", "route": "refused", "recorded": False,
                            "reason": "claim_with_actions",
                            "detail": "send claim in its own request, after you have looked at the "
                                      "evidence the actions returned"})
            break
        marker = kind == "key" and str(action.get("keys", "")).strip() in MARKER_KEYS
        if kind not in ("claim", "guide", "zoom", "a11y_observe", "screenshot") and not marker:
            acted_in_batch = True
            if kind not in ("zoom_click", "click_in_zoom", "click_series"):
                _ZOOM.note_act()                 # keys, typing, raw pointer, do: newer than any evidence
"""
V27_AUDIT_OLD = V26_AUDIT_NEW.split("\n")[0] + "\n"
V27_AUDIT_NEW = """    if kind == "click_series":                   # aimlayer v27: one click_detail per step
        for c in res.pop("_details", None) or []:
            if c.get("result") == "zoom_only":
                continue
            audit({"op": "input", "type": "click_detail", "series": True, "result": c.get("result"),
                   "reason": c.get("reason"), "target_box": c.get("target_box"),
                   "mark": c.get("mark"), "confirmed": c.get("confirmed"),
                   "counted_as_miss": c.get("counted_as_miss"), "clicked": c.get("clicked"),
                   "would_click": c.get("would_click"), "zoom": c.get("zoom"),
                   "shot": False, "readback": c.get("readback"),
                   "snap": c.get("snap"), "shell_menu": c.get("shell_menu")})
""" + V27_AUDIT_OLD


# v28 (2026-11-27, after the Codex review): one lock around every request that touches the desktop,
# so two requests cannot interleave (a move between another request's hover and click, a preview
# replaced before its confirm, evidence taken during an action); direct window/launch requests count
# as actions for claim freshness; click_detail records the button.
V28_LOCK_OLD = """_SHOT_LOCK = threading.Lock()
"""
V28_LOCK_NEW = """_SHOT_LOCK = threading.Lock()
_DESK_LOCK = threading.RLock()   # aimlayer v28: one desktop request at a time
"""
V28_HANDLER_OLD = """            op = request.get("op")
            if MOUSE_ONLY.is_file() and op in ("a11y", "windows", "windows_activate", "launch",
                                               "find", "click_element"):"""
V28_HANDLER_NEW = """            op = request.get("op")
            if op != "status":                   # aimlayer v28: serialise desktop requests
                _DESK_LOCK.acquire()
                self._desk_locked = True
            if op in ("windows_activate", "launch", "click_element", "act_and_screenshot"):
                _ZOOM.note_act()                 # aimlayer v28: these act outside do_input
            if MOUSE_ONLY.is_file() and op in ("a11y", "windows", "windows_activate", "launch",
                                               "find", "click_element"):"""
V28_RELEASE_OLD = """        except Exception as exc:
            if not sent:
                self._send({"status": 500, "error": type(exc).__name__ + ": " + str(exc)[:200]})
"""
V28_RELEASE_NEW = """        except Exception as exc:
            if not sent:
                self._send({"status": 500, "error": type(exc).__name__ + ": " + str(exc)[:200]})
        finally:
            if getattr(self, "_desk_locked", False):   # aimlayer v28
                self._desk_locked = False
                _DESK_LOCK.release()
"""
V28_DETAIL_OLD = """               "would_click": res.get("would_click"), "zoom": res.get("zoom"),
               "shot": bool(res.get("shot")), "readback": res.get("readback"),"""
V28_DETAIL_NEW = """               "would_click": res.get("would_click"), "zoom": res.get("zoom"),
               "button": res.get("button"), "check_failed": res.get("check_failed"),
               "shot": bool(res.get("shot")), "readback": res.get("readback"),"""


# v29 (2026-12-02, cold start with a second Muse): launch on an app that is already running brings
# its window to the front (Activities search, verified by AT-SPI) instead of starting a second copy;
# "new_window": true starts another one on purpose. src/aimlayer/apps.py copied as aimlayer_apps.py.
V29_IMPORT_OLD = V26_IMPORT_NEW.split("\n")[1] + "\n"
V29_IMPORT_NEW = V29_IMPORT_OLD + "import aimlayer_apps  # noqa: E402  (aimlayer v29: launch finds running apps)\n"
V29_LAUNCH_OLD = """def do_launch(desktop: str | None = None, app: str | None = None, wait_sec: float = 8.0) -> dict:
    require_enabled()
    desk = resolve_desktop(desktop, app)
"""
V29_LAUNCH_NEW = """def do_launch(desktop: str | None = None, app: str | None = None, wait_sec: float = 8.0,
              new_window: bool = False) -> dict:
    require_enabled()
    desk = resolve_desktop(desktop, app)
    if not new_window:                           # aimlayer v29: running app -> its window, not a copy
        dpath = next((p for p in (Path.home() / ".local/share/applications" / desk,
                                  Path("/usr/share/applications") / desk) if p.is_file()), None)
        dtext = dpath.read_text(encoding="utf-8", errors="replace") if dpath else ""
        open_w = aimlayer_apps.running_windows(do_windows()["windows"], aimlayer_apps.desktop_names(dtext, desk))
        if open_w:
            w = open_w[0]
            search = aimlayer_apps.desktop_title(dtext) or w["app"]
            try:
                fr = aimlayer_a11y.focus_app(_A11Y, w["app"], search, type_via_keys_ime_safe,
                                             lambda: ydotool(["key", "28:1", "28:0"]))
            except Exception as exc:
                fr = {"route": "fallback", "reason": "%s: %s" % (type(exc).__name__, str(exc)[:120])}
            front = fr.get("verified") == "atspi_state"
            audit({"op": "launch", "desktop": desk, "already_running": True, "front": front,
                   "reason": fr.get("reason")})
            return {"launched": False, "already_running": True, "desktop": desk,
                    "window": {k: w.get(k) for k in ("id", "app", "title")}, "brought_to_front": front,
                    "reason": fr.get("reason"),
                    "note": ("the app was already running; its window is now in front" if front else
                             "the app is already running, but its window could not be brought to the "
                             "front: click its Dock icon. Nothing new was started. Send "
                             "'new_window': true only if you really want a second window")}
"""
V29_HANDLER_OLD = """                result = do_launch(
                    desktop=request.get("desktop"), app=request.get("app"),
                    wait_sec=float(request.get("wait_sec", 8.0)),
                )"""
V29_HANDLER_NEW = """                result = do_launch(
                    desktop=request.get("desktop"), app=request.get("app"),
                    wait_sec=float(request.get("wait_sec", 8.0)),
                    new_window=request.get("new_window") is True,   # aimlayer v29
                )"""


# v30 (2026-12-02, second cold-start run): a batch that stops early says so; launch also recognises
# the new window by the names in the .desktop file (it reported appeared: false for Calculator).
V30_RETURN_OLD = """    if results:
        return {"applied": applied, "results": results, "summary": aimlayer_a11y.summarize(results)}
    return {"applied": applied}"""
V30_RETURN_NEW = """    out = {"applied": applied}
    if results:
        out.update(results=results, summary=aimlayer_a11y.summarize(results))
    if applied < len(actions):                   # aimlayer v30: say why the rest did not run
        last = results[-1] if results else {}
        out.update(not_run=len(actions) - applied, stopped_after=applied,
                   stop_reason=last.get("result") or last.get("reason") or last.get("route"),
                   note="the batch stopped after action %d (%s); the later actions were not run. "
                        "A batch stops at the first action that is not plainly done (a fallback, a "
                        "refusal, not_verified, a preview). Look, then send the rest again"
                        % (applied, last.get("result") or last.get("reason") or last.get("route")))
    return out"""
V30_APPEARED_OLD = """    needle = base.lower().replace(".desktop", "")"""
V30_APPEARED_NEW = """    needle = base.lower().replace(".desktop", "")
    _dp = next((p for p in (Path.home() / ".local/share/applications" / desk,
                            Path("/usr/share/applications") / desk) if p.is_file()), None)
    _names = aimlayer_apps.desktop_names(_dp.read_text(encoding="utf-8", errors="replace") if _dp else "", desk)"""
V30_MATCH_OLD = """                if needle in (w.get("app") or "").lower() or needle in (w.get("title") or "").lower():"""
V30_MATCH_NEW = """                if needle in (w.get("app") or "").lower() or needle in (w.get("title") or "").lower() \
                        or aimlayer_apps.running_windows([w], _names):   # aimlayer v30"""


EDITS = [
    ("import", IMPORT_OLD, IMPORT_NEW),
    ("route with keyboard (v2)", ROUTE_V1, ROUTE_V2),
    ("route with paste (v3)", ROUTE_V2, ROUTE_V3),
    ("zoom route (v4)", ROUTE_V3, ROUTE_V4),
    ("key guard route (v5)", ROUTE_V4, ROUTE_V5),
    ("do_input head", INPUT_SIG_OLD, INPUT_SIG_NEW),
    ("do_input return", INPUT_RET_OLD, INPUT_RET_NEW),
    ("act_and_screenshot", ACT_OLD, ACT_NEW),
    ("windows_activate titlebar", TITLEBAR_OLD, TITLEBAR_NEW),
    ("windows_activate FocusApp", FOCUSAPP_OLD, FOCUSAPP_NEW),
    ("windows_activate verify", ACTIVATE_RET_OLD, ACTIVATE_RET_NEW),
    ("audit enter and expect (v3)", AUDIT_OLD, AUDIT_NEW),
    ("batch summary (v3)", SUMMARY_OLD, SUMMARY_NEW),
    ("zoom kinds (v4)", KINDS_OLD, KINDS_NEW),
    ("zoom dispatch (v4)", DISPATCH_OLD, DISPATCH_NEW),
    ("zoom errors (v4)", EXCEPT_OLD, EXCEPT_NEW),
    ("zoom audit (v4)", AUDIT_V4_OLD, AUDIT_V4_NEW),
    ("strict clicks (v4)", STRICT_OLD, STRICT_NEW),
    ("key guard (v5)", KEYGUARD_OLD, KEYGUARD_NEW),
    ("signature app (v6)", SIG_OLD, SIG_NEW),
    ("key guard needs app (v6)", GUARD_STRICT_OLD, GUARD_STRICT_NEW),
    ("key guard message (v6)", GUARD_MSG_OLD, GUARD_MSG_NEW),
    ("key guard log (v6)", GUARD_OK_OLD, GUARD_OK_NEW),
    ("read-back lengths (v6)", OBS_OLD, OBS_NEW),
    ("signature toplevels (v7)", SIG7_OLD, SIG7_NEW),
    ("space key (v8)", ROUTE8_OLD, ROUTE8_NEW),
    ("zoom click resync (v9)", ZCLICK_OLD, ZCLICK_NEW),
    ("zoom route resyncs (v9)", ZROUTE_OLD, ZROUTE_NEW),
    ("do route (v10)", V10_OLD, V10_NEW),
    ("do kinds (v10)", V10_KINDS_OLD, V10_KINDS_NEW),
    ("do dispatch (v10)", V10_DISPATCH_OLD, V10_DISPATCH_NEW),
    ("do errors (v10)", V10_EXCEPT_OLD, V10_EXCEPT_NEW),
    ("do audit (v10)", V10_AUDIT_OLD, V10_AUDIT_NEW),
    ("wl-copy without pipes (v11)", V11_WL_OLD, V11_WL_NEW),
    ("paste restore delay (v11)", V11_PASTE_OLD, V11_PASTE_NEW),
    ("no partial typing (v11)", V11_FALLBACK_OLD, V11_FALLBACK_NEW),
    ("gtk-launch without pipes (v11)", V11_LAUNCH_OLD, V11_LAUNCH_NEW),
    ("gio launch without pipes (v11)", V11_GIO_OLD, V11_GIO_NEW),
    ("re-home away from the top bar (v12)", V12_SYNC_OLD, V12_SYNC_NEW),
    ("mouse-only flag (v13)", V13_FLAG_OLD, V13_FLAG_NEW),
    ("mouse-only input (v13)", V13_INPUT_OLD, V13_INPUT_NEW),
    ("mouse-only tree diff (v13)", V13_TREE_OLD, V13_TREE_NEW),
    ("mouse-only ops (v13)", V13_OPS_OLD, V13_OPS_NEW),
    ("zoom move before click (v14)", V14_CLICK_OLD, V14_CLICK_NEW),
    ("zoom route move (v14)", V14_ROUTE_OLD, V14_ROUTE_NEW),
    ("click detail audit (v16)", V16_AUDIT_OLD, V16_AUDIT_NEW),
    ("park pointer after click (v19)", V19_ROUTE_OLD, V19_ROUTE_NEW),
    ("click detail shot (v19)", V19_AUDIT_OLD, V19_AUDIT_NEW),
    ("click detail read-back (v20)", V20_AUDIT_OLD, V20_AUDIT_NEW),
    ("mouse-only hides read-back (v20)", V20_HIDE_OLD, V20_HIDE_NEW),
    ("park on the top bar (v21)", V21_PARK_OLD, V21_PARK_NEW),
    ("zoom_click dispatch (v22)", V22_DISPATCH_OLD, V22_DISPATCH_NEW),
    ("zoom_click audit region (v22)", V22_REGION_OLD, V22_REGION_NEW),
    ("zoom_click audit window (v22)", V22_WIN_OLD, V22_WIN_NEW),
    ("zoom_click click detail (v22)", V22_DETAIL_OLD, V22_DETAIL_NEW),
    ("zoom_click mouse only (v22)", V22_MOUSE_OLD, V22_MOUSE_NEW),
    ("zoom_click kinds (v22)", V22_KINDS_OLD, V22_KINDS_NEW),
    ("close Shell menus first (v24)", V24_ROUTE_OLD, V24_ROUTE_NEW),
    ("click detail snap and menu (v24)", V24_AUDIT_OLD, V24_AUDIT_NEW),
    ("claim import (v25)", V25_IMPORT_OLD, V25_IMPORT_NEW),
    ("claim dispatch (v25)", V25_DISPATCH_OLD, V25_DISPATCH_NEW),
    ("claim errors (v25)", V25_EXCEPT_OLD, V25_EXCEPT_NEW),
    ("claim mouse only (v25)", V25_MOUSE_OLD, V25_MOUSE_NEW),
    ("claim kinds (v25)", V25_KINDS_OLD, V25_KINDS_NEW),
    ("claim audit (v25)", V25_AUDIT_OLD, V25_AUDIT_NEW),
    ("guide import (v26)", V26_IMPORT_OLD, V26_IMPORT_NEW),
    ("series and guide dispatch (v26)", V26_DISPATCH_OLD, V26_DISPATCH_NEW),
    ("series and guide mouse only (v26)", V26_MOUSE_OLD, V26_MOUSE_NEW),
    ("series and guide kinds (v26)", V26_KINDS_OLD, V26_KINDS_NEW),
    ("series audit (v26)", V26_AUDIT_OLD, V26_AUDIT_NEW),
    ("unknown action points to guide (v26)", V26_UNKNOWN_OLD, V26_UNKNOWN_NEW),
    ("Shell menu Escape guarded (v27)", V27_CLOSE_OLD, V27_CLOSE_NEW),
    ("claim batch rule and note_act (v27)", V27_LOOP_OLD, V27_LOOP_NEW),
    ("series click detail (v27)", V27_AUDIT_OLD, V27_AUDIT_NEW),
    ("desktop lock (v28)", V28_LOCK_OLD, V28_LOCK_NEW),
    ("serialise requests, note direct actions (v28)", V28_HANDLER_OLD, V28_HANDLER_NEW),
    ("release desktop lock (v28)", V28_RELEASE_OLD, V28_RELEASE_NEW),
    ("click detail button (v28)", V28_DETAIL_OLD, V28_DETAIL_NEW),
    ("apps import (v29)", V29_IMPORT_OLD, V29_IMPORT_NEW),
    ("launch finds running apps (v29)", V29_LAUNCH_OLD, V29_LAUNCH_NEW),
    ("launch new_window flag (v29)", V29_HANDLER_OLD, V29_HANDLER_NEW),
    ("batch says where it stopped (v30)", V30_RETURN_OLD, V30_RETURN_NEW),
    ("launch names for the new window (v30)", V30_APPEARED_OLD, V30_APPEARED_NEW),
    ("launch window match (v30)", V30_MATCH_OLD, V30_MATCH_NEW),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--helper", type=Path, default=DEFAULT_HELPER)
    ap.add_argument("--check", action="store_true", help="only report, change nothing")
    a = ap.parse_args()
    src = a.helper.read_text(encoding="utf-8")
    modules = [(REPO / "src/aimlayer/a11y.py", a.helper.parent / "aimlayer_a11y.py"),
               (REPO / "src/aimlayer/zoom.py", a.helper.parent / "aimlayer_zoom.py"),
               (REPO / "src/aimlayer/marks.py", a.helper.parent / "aimlayer_marks.py"),
               (REPO / "src/aimlayer/cleanup.py", a.helper.parent / "aimlayer_cleanup.py"),
               (REPO / "src/aimlayer/doit.py", a.helper.parent / "aimlayer_doit.py"),
               (REPO / "src/aimlayer/claim.py", a.helper.parent / "aimlayer_claim.py"),
               (REPO / "src/aimlayer/guide.py", a.helper.parent / "aimlayer_guide.py"),
               (REPO / "src/aimlayer/apps.py", a.helper.parent / "aimlayer_apps.py")]
    out = src
    for i, (name, old, new) in enumerate(EDITS):
        if new in out:
            continue                                  # already applied
        upgraded, seen = new, False
        for _, o2, n2 in EDITS[i + 1:]:
            upgraded = upgraded.replace(o2, n2)
            if upgraded in out:
                seen = True                           # applied, then upgraded at least once
                break
        if seen:
            continue
        if name == "import" and MARK in out:
            continue
        n = out.count(old)
        if n == 0 and any(n2 in out for _, _, n2 in EDITS[i + 1:]):
            # a later edit is already in the helper and rewrote this spot (v27 inserted lines
            # inside the v13 input check): this one is applied and superseded
            continue
        if n != 1:
            sys.exit("anchor %r found %d times; helper differs from the expected version, "
                     "nothing written" % (name, n))
        out = out.replace(old, new)
        print("edit:", name)
    if out == src:
        print("helper already up to date")
    stale = [(m, d) for m, d in modules
             if not d.is_file() or d.read_text(encoding="utf-8") != m.read_text(encoding="utf-8")]
    for m, d in modules:
        print("module %s:" % d.name, "will copy" if (m, d) in stale else "up to date")
    if a.check:
        return
    compile(out, str(a.helper), "exec")
    if out != src:
        a.helper.write_text(out, encoding="utf-8")
    for m, d in stale:
        shutil.copyfile(m, d)
    print("done")


if __name__ == "__main__":
    main()
