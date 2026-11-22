"""Decoy windows for Gate 2: they provoke the mistakes the cleanup must undo, and log every click,
so the ground truth does not depend on the controller or on the layer.

  python3 -m aimlayer.harness.decoy_app --kind KIND --log PATH [--control PATH] [--title T]

Kinds (each window is one big teal button, colour DECOY_RGB, so a test can find it on a screenshot):
  cover          maximised window; a click on it is a click on an already-open other window (case a)
  raise          normal window; writing "raise" to the control file hides and re-shows it, so it comes
                 back on top of the target without being clicked (present() alone is refused by
                 GNOME focus-stealing prevention, tested 2026-11-22); a click on it is case a
  opens_window   a click opens a new dialog window "Decoy dialog"; Esc or Ctrl+W closes it (case b)
  menu           a click opens a popover menu; Esc closes it (case b, popup)
  opens_process  a click starts a new process: a "child" decoy window (case c)
  child          what opens_process starts
Log lines: {"t", "kind", "pid", "event": "start"|"click"|"dialog_open"|"dialog_close"|"menu_open"|
"spawned"|"raise"|"stop", ...}.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

KINDS = ("cover", "raise", "opens_window", "menu", "opens_process", "child")
DECOY_RGB = (26, 188, 156)          # 1abc9c teal (the Ubuntu wallpaper is orange)
CSS = b"""
button.decoy { background: #1abc9c; color: #000000; font-size: 28px; border-radius: 0; }
"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.decoy_app")
    ap.add_argument("--kind", required=True, choices=KINDS)
    ap.add_argument("--log", required=True)
    ap.add_argument("--control")
    ap.add_argument("--title")
    a = ap.parse_args(argv)

    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gio, GLib, GLibUnix, Gtk

    log_fp = open(a.log, "a", encoding="utf-8")

    def log(event, **kw):
        log_fp.write(json.dumps(dict(t=time.time(), kind=a.kind, pid=os.getpid(), event=event, **kw)) + "\n")
        log_fp.flush()

    app = Gtk.Application(application_id="com.aimlayer.Decoy", flags=Gio.ApplicationFlags.NON_UNIQUE)
    state = {}

    def open_dialog(parent):
        d = Gtk.Window(title="Decoy dialog", transient_for=parent, modal=False)
        d.set_default_size(420, 260)
        d.set_child(Gtk.Label(label="Decoy dialog (Esc closes)"))
        keys = Gtk.EventControllerKey()

        def on_key(_c, keyval, _code, mods):
            ctrl = bool(mods & Gdk.ModifierType.CONTROL_MASK)
            if keyval == Gdk.KEY_Escape or (ctrl and keyval in (Gdk.KEY_w, Gdk.KEY_W)):
                log("dialog_close", key="Escape" if keyval == Gdk.KEY_Escape else "ctrl+w")
                d.close()
                return True
            return False

        keys.connect("key-pressed", on_key)
        d.add_controller(keys)
        log("dialog_open")
        d.present()

    def on_activate(app):
        disp = Gdk.Display.get_default()
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(disp, prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        win = Gtk.ApplicationWindow(application=app, title=a.title or "Decoy %s" % a.kind)
        win.set_default_size(640, 420)
        btn = Gtk.Button(label="Decoy %s" % a.kind)
        btn.add_css_class("decoy")
        win.set_child(btn)
        if a.kind == "menu":
            menu = Gio.Menu()
            menu.append("Decoy item one", "app.none")
            menu.append("Decoy item two", "app.none")
            pop = Gtk.PopoverMenu.new_from_model(menu)
            pop.set_parent(btn)
            pop.connect("closed", lambda *_: log("menu_close"))
            state["pop"] = pop

        def on_click(_b):
            log("click")
            if a.kind == "opens_window":
                open_dialog(win)
            elif a.kind == "menu":
                log("menu_open")
                state["pop"].popup()
            elif a.kind == "opens_process":
                cmd = [sys.executable, "-m", "aimlayer.harness.decoy_app", "--kind", "child", "--log", a.log]
                p = subprocess.Popen(cmd, env=os.environ.copy(), stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, start_new_session=True)
                log("spawned", child=p.pid)

        btn.connect("clicked", on_click)
        win.connect("close-request", lambda *_: (app.quit(), False)[1])
        if a.kind == "cover":
            win.maximize()
        if a.control:
            ctl = Path(a.control)

            def poll():
                if ctl.exists():
                    cmd = ctl.read_text().strip()
                    ctl.unlink()
                    if cmd == "raise":
                        log("raise")
                        win.set_visible(False)
                        GLib.timeout_add(200, lambda: (win.present(), False)[1])
                return True

            GLib.timeout_add(150, poll)
        log("start", title=win.get_title())
        win.present()

    app.connect("activate", on_activate)

    def on_term():
        log("stop")
        app.quit()
        return False

    app._term = on_term
    GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, on_term)
    try:
        return int(app.run([sys.argv[0]]) or 0)
    finally:
        log_fp.close()


if __name__ == "__main__":
    sys.exit(main())
