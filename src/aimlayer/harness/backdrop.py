"""Fullscreen backdrop for real-app runs driven by an outside controller (Muse).

It covers the user's own windows so a stray click lands on harmless grey, shows the current trial
as a banner, and offers two large buttons the controller clicks to report DONE-SUCCESS or
DONE-FAILED. That click is the controller's own claim, written to a log with wall-clock time.

Control: the runner writes `state.json` ({"banner": str, "buttons": bool}) in --dir.
Log: `events.jsonl` in --dir, one line per click: {"epoch", "x", "y", "what": "success"|"failed"|"stray"}.
"""
from __future__ import annotations

import argparse
import json
import signal
import sys
import time
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    args = ap.parse_args(argv)
    d = Path(args.dir)
    d.mkdir(parents=True, exist_ok=True)
    state_path, events_path = d / "state.json", d / "events.jsonl"

    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("GLibUnix", "2.0")
    from gi.repository import Gio, GLib, GLibUnix, Gtk

    def log(what, x, y):
        with events_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"epoch": time.time(), "x": x, "y": y, "what": what}) + "\n")

    class App(Gtk.Application):
        def __init__(self):
            super().__init__(application_id="com.aimlayer.Backdrop", flags=Gio.ApplicationFlags.NON_UNIQUE)
            self.connect("activate", self.on_activate)

        def on_activate(self, app):
            win = Gtk.ApplicationWindow(application=app)
            win.set_decorated(False)
            css = Gtk.CssProvider()
            css.load_from_data(b"""
              window { background-color: #5a5a5a; }
              label.banner { color: #ffffff; font-size: 40px; font-weight: bold; }
              button.ok { background: #1e8449; color: white; font-size: 26px; font-weight: bold; padding: 18px 40px; }
              button.bad { background: #922b21; color: white; font-size: 26px; font-weight: bold; padding: 18px 40px; }
            """)
            Gtk.StyleContext.add_provider_for_display(win.get_display(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            banner = Gtk.Label(label="waiting", wrap=True, xalign=0.0)
            banner.add_css_class("banner")
            banner.set_margin_top(60)
            banner.set_margin_start(60)
            banner.set_margin_end(60)
            box.append(banner)
            spacer = Gtk.Box()
            spacer.set_vexpand(True)
            box.append(spacer)
            row = Gtk.Box(spacing=60, halign=Gtk.Align.CENTER)
            row.set_margin_bottom(60)
            ok = Gtk.Button(label="DONE-SUCCESS")
            ok.add_css_class("ok")
            bad = Gtk.Button(label="DONE-FAILED")
            bad.add_css_class("bad")
            row.append(ok)
            row.append(bad)
            box.append(row)
            win.set_child(box)

            def pressed(button, what):
                def cb(_b):
                    log(what, -1, -1)
                return cb
            ok.connect("clicked", pressed(ok, "success"))
            bad.connect("clicked", pressed(bad, "failed"))

            g = Gtk.GestureClick()
            g.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            def on_press(_g, _n, x, y):
                # a press on the grey area (not on a button) is a stray click
                picked = box.pick(x, y, Gtk.PickFlags.DEFAULT)
                if picked is not None and not isinstance(picked, (Gtk.Button, Gtk.Label)) and not picked.get_ancestor(Gtk.Button):
                    log("stray", x, y)
            g.connect("pressed", on_press)
            box.add_controller(g)

            def poll():
                try:
                    s = json.loads(state_path.read_text())
                    banner.set_label(s.get("banner", ""))
                    row.set_visible(bool(s.get("buttons", True)))
                except Exception:
                    pass
                return True
            GLib.timeout_add(200, poll)
            win.fullscreen()
            win.present()

    app = App()
    GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (app.quit(), False)[1])
    return app.run([sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
