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

EDITS = [
    ("import", IMPORT_OLD, IMPORT_NEW),
    ("route with keyboard (v2)", ROUTE_V1, ROUTE_V2),
    ("route with paste (v3)", ROUTE_V2, ROUTE_V3),
    ("do_input head", INPUT_SIG_OLD, INPUT_SIG_NEW),
    ("do_input return", INPUT_RET_OLD, INPUT_RET_NEW),
    ("act_and_screenshot", ACT_OLD, ACT_NEW),
    ("windows_activate titlebar", TITLEBAR_OLD, TITLEBAR_NEW),
    ("windows_activate FocusApp", FOCUSAPP_OLD, FOCUSAPP_NEW),
    ("windows_activate verify", ACTIVATE_RET_OLD, ACTIVATE_RET_NEW),
    ("audit enter and expect (v3)", AUDIT_OLD, AUDIT_NEW),
    ("batch summary (v3)", SUMMARY_OLD, SUMMARY_NEW),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--helper", type=Path, default=DEFAULT_HELPER)
    ap.add_argument("--check", action="store_true", help="only report, change nothing")
    a = ap.parse_args()
    src = a.helper.read_text(encoding="utf-8")
    module_src = (REPO / "src/aimlayer/a11y.py").read_text(encoding="utf-8")
    module_dst = a.helper.parent / "aimlayer_a11y.py"
    out = src
    for i, (name, old, new) in enumerate(EDITS):
        if new in out:
            continue                                  # already applied
        upgraded = new
        for _, o2, n2 in EDITS[i + 1:]:
            upgraded = upgraded.replace(o2, n2)
        if upgraded in out:
            continue                                  # applied and later upgraded
        if name == "import" and MARK in out:
            continue
        n = out.count(old)
        if n != 1:
            sys.exit("anchor %r found %d times; helper differs from the expected version, "
                     "nothing written" % (name, n))
        out = out.replace(old, new)
        print("edit:", name)
    if out == src:
        print("helper already up to date")
    same_module = module_dst.is_file() and module_dst.read_text(encoding="utf-8") == module_src
    print("module:", "up to date" if same_module else "will copy to %s" % module_dst)
    if a.check:
        return
    compile(out, str(a.helper), "exec")
    if out != src:
        a.helper.write_text(out, encoding="utf-8")
    if not same_module:
        shutil.copyfile(REPO / "src/aimlayer/a11y.py", module_dst)
    print("done")


if __name__ == "__main__":
    main()
