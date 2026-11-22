"""Aim Board: a test window whose buttons are drawn, so AT-SPI cannot see or press them (like games
or apps that draw their own UI). Gate 2 uses it for the screenshot-only targets and for three of
the provoked mistakes.

  python3 -m aimlayer.harness.aim_board --log PATH [--traps Blue:dialog,Green:menu,Plum:process]

A click on a drawn button sets the status label (a real GTK label, readable over AT-SPI) to
"Last pressed: <name>". A trapped button does something else on its FIRST click only:
  dialog   opens a window "Unexpected dialog" (Esc closes it); the status does not change
  menu     opens a popover menu at the click (Esc closes it); the status does not change
  process  starts a new process (a decoy "child" window); the status does not change
The second click on a trapped button works normally. Log lines: {"t", "event": "start" | "press" |
"trap" | "dialog_close" | "menu_close" | "stop", "x", "y", "button", "trap", "child"}.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time

# name, x, y, w, h (window pixels), fill colour
BUTTONS = [
    ("Red", 80, 90, 120, 48, (0.80, 0.25, 0.22)),
    ("Blue", 330, 120, 64, 32, (0.20, 0.40, 0.80)),
    ("Green", 560, 80, 40, 28, (0.25, 0.60, 0.30)),
    ("Plum", 160, 300, 56, 36, (0.55, 0.30, 0.55)),
    ("Gold", 420, 330, 32, 24, (0.80, 0.65, 0.15)),
    ("Navy", 650, 280, 90, 40, (0.15, 0.20, 0.45)),
    ("Grey", 300, 470, 28, 22, (0.45, 0.45, 0.45)),
]
WIN_W, WIN_H = 820, 600


def hit(x, y):
    for name, bx, by, bw, bh, _ in BUTTONS:
        if bx <= x < bx + bw and by <= y < by + bh:
            return name
    return None


def parse_traps(text):
    out = {}
    for part in filter(None, (text or "").split(",")):
        name, kind = part.split(":")
        if kind not in ("dialog", "menu", "process") or name not in [b[0] for b in BUTTONS]:
            raise SystemExit("bad trap %r" % part)
        out[name] = kind
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.aim_board")
    ap.add_argument("--log", required=True)
    ap.add_argument("--traps", default="")
    a = ap.parse_args(argv)
    traps = parse_traps(a.traps)

    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gio, GLib, GLibUnix, Gtk

    fp = open(a.log, "a", encoding="utf-8")

    def log(event, **kw):
        fp.write(json.dumps(dict(t=time.time(), event=event, pid=os.getpid(), **kw)) + "\n")
        fp.flush()

    app = Gtk.Application(application_id="com.aimlayer.AimBoard", flags=Gio.ApplicationFlags.NON_UNIQUE)
    fired = set()

    def on_activate(app):
        win = Gtk.ApplicationWindow(application=app, title="Aim Board")
        win.set_default_size(WIN_W, WIN_H)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        status = Gtk.Label(label="Last pressed: none")
        status.set_margin_top(8)
        status.set_margin_bottom(8)
        area = Gtk.DrawingArea()
        area.set_content_width(WIN_W)
        area.set_content_height(WIN_H - 40)
        area.set_vexpand(True)

        def draw(_a, cr, w, h):
            cr.set_source_rgb(0.93, 0.93, 0.90)
            cr.paint()
            for name, x, y, bw, bh, rgb in BUTTONS:
                cr.set_source_rgb(*rgb)
                cr.rectangle(x, y, bw, bh)
                cr.fill()
                cr.set_source_rgb(1, 1, 1)
                cr.set_font_size(max(9, min(14, bh * 0.45)))
                ext = cr.text_extents(name)
                cr.move_to(x + (bw - ext.width) / 2 - ext.x_bearing, y + (bh - ext.height) / 2 - ext.y_bearing)
                cr.show_text(name)

        area.set_draw_func(draw)

        def open_dialog():
            d = Gtk.Window(title="Unexpected dialog", transient_for=win)
            d.set_default_size(380, 200)
            d.set_child(Gtk.Label(label="Unexpected dialog (Esc closes it)"))
            keys = Gtk.EventControllerKey()

            def on_key(_c, keyval, _code, _mods):
                if keyval == Gdk.KEY_Escape:
                    log("dialog_close")
                    d.close()
                    return True
                return False

            keys.connect("key-pressed", on_key)
            d.add_controller(keys)
            d.present()

        def open_menu(x, y):
            menu = Gio.Menu()
            menu.append("Unexpected item", "app.none")
            pop = Gtk.PopoverMenu.new_from_model(menu)
            pop.set_parent(area)
            r = Gdk.Rectangle()
            r.x, r.y, r.width, r.height = int(x), int(y), 1, 1
            pop.set_pointing_to(r)
            pop.connect("closed", lambda *_: log("menu_close"))
            pop.popup()

        click = Gtk.GestureClick()

        def pressed(_g, _n, x, y):
            name = hit(x, y)
            trap = traps.get(name) if name and name not in fired else None
            if trap:
                fired.add(name)
                extra = {}
                if trap == "dialog":
                    open_dialog()
                elif trap == "menu":
                    open_menu(x, y)
                else:
                    p = subprocess.Popen([sys.executable, "-m", "aimlayer.harness.decoy_app", "--kind",
                                          "child", "--log", a.log + ".child"], stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, start_new_session=True)
                    extra["child"] = p.pid
                log("trap", x=x, y=y, button=name, trap=trap, **extra)
                return
            log("press", x=x, y=y, button=name)
            if name:
                status.set_label("Last pressed: %s" % name)

        click.connect("pressed", pressed)
        area.add_controller(click)
        box.append(status)
        box.append(area)
        win.set_child(box)
        win.connect("close-request", lambda *_: (app.quit(), False)[1])
        log("start", traps=traps)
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
        fp.close()


if __name__ == "__main__":
    sys.exit(main())
