"""Fullscreen GTK4 fixture window with a seeded target layout and a click log.

``--layout-only`` writes the layout file and does not import GTK, so it runs
without a display. Normal mode opens one undecorated fullscreen window on the
primary monitor.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
from pathlib import Path

from .layout import generate_layout

_POLL_MS = 100


def _rgb(hex_code: str) -> tuple[float, float, float]:
    value = int(hex_code, 16)
    return (
        ((value >> 16) & 255) / 255.0,
        ((value >> 8) & 255) / 255.0,
        (value & 255) / 255.0,
    )


# Flat colours. Cairo rounds n/255 back to the same 8-bit channel.
_GREY = _rgb("808080")
_RED = _rgb("c0392b")
_GREEN = _rgb("27ae60")


def find_target(targets: list[dict], x: float, y: float) -> str | None:
    """Id of the target whose half-open rect contains (x, y), or None.

    A rect ``[left, top, w, h]`` covers ``[left, left+w) x [top, top+h)``, the
    same pixels the drawing area fills.
    """
    for target in targets:
        left, top, width, height = target["rect"]
        if left <= x < left + width and top <= y < top + height:
            return target["id"]
    return None


def paint_fixture(cr, width: int, height: int, targets: list[dict], hit_ids: set[str]) -> None:
    """Paint the grey field and each target square at its exact logical size."""
    import cairo

    cr.save()
    try:
        cr.set_antialias(cairo.ANTIALIAS_NONE)
        cr.set_source_rgb(*_GREY)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        for target in targets:
            cr.set_source_rgb(*(_GREEN if target["id"] in hit_ids else _RED))
            x, y, w, h = target["rect"]
            cr.rectangle(x, y, w, h)
            cr.fill()
    finally:
        cr.restore()


def write_layout_file(path: Path, seed: int, screen_w: int, screen_h: int,
                      scale: float, targets: list[dict]) -> None:
    """Replace ``path`` with the layout JSON. Rects are logical window pixels."""
    scale_value: int | float = int(scale) if float(scale).is_integer() else float(scale)
    payload = {
        "seed": seed,
        "screen": [screen_w, screen_h],
        "scale": scale_value,
        "targets": targets,
    }
    text = json.dumps(payload, allow_nan=False) + "\n"
    path = Path(path)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def parse_screen(text: str) -> tuple[int, int]:
    """Parse ``WxH`` (for example ``2560x1440``)."""
    parts = text.split("x")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"invalid --screen {text!r}, expected WxH")
    width, height = int(parts[0]), int(parts[1])
    if width <= 0 or height <= 0:
        raise ValueError(f"invalid --screen {text!r}, expected WxH")
    return width, height


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="aimlayer.harness.fixture_app")
    parser.add_argument("--layout-seed", type=int, required=True)
    parser.add_argument("--layout-out", type=Path, required=True)
    parser.add_argument("--click-log", type=Path, required=True)
    parser.add_argument("--control", type=Path, default=None)
    parser.add_argument("--screen", default=None, help="WxH, required with --layout-only")
    parser.add_argument("--layout-only", action="store_true",
                        help="write the layout file and exit; do not open a window")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.layout_only:
        return _layout_only(args)
    return _run_window(args)


def _layout_only(args: argparse.Namespace) -> int:
    if not args.screen:
        print("--layout-only requires --screen WxH", file=sys.stderr)
        return 2
    try:
        screen_w, screen_h = parse_screen(args.screen)
        targets = generate_layout(args.layout_seed, screen_w, screen_h)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    # No monitor is queried in this mode. Scale 1 keeps the file schema intact.
    try:
        write_layout_file(args.layout_out, args.layout_seed, screen_w, screen_h, 1, targets)
    except OSError as exc:
        print(f"cannot write layout: {exc}", file=sys.stderr)
        return 1
    return 0


def _run_window(args: argparse.Namespace) -> int:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    gi.require_version("GLibUnix", "2.0")
    from gi.repository import Gdk, Gio, GLib, GLibUnix, Gtk

    return_code = {"value": 0}
    log_fp: dict = {}
    sources: dict = {}

    def append_log(record: dict) -> None:
        fp = log_fp["fp"]
        fp.write(json.dumps(record, allow_nan=False) + "\n")
        fp.flush()

    class FixtureApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(
                application_id="com.aimlayer.Fixture",
                flags=Gio.ApplicationFlags.NON_UNIQUE,
            )
            self.connect("activate", self._on_activate)
            self.connect("shutdown", self._on_shutdown)

        def _on_shutdown(self, _app) -> None:
            source_id = sources.pop("control", None)
            if source_id is not None:
                GLib.source_remove(source_id)
            fp = log_fp.get("fp")
            if fp is not None and not fp.closed:
                fp.flush()
                fp.close()

        def _on_activate(self, app) -> None:
            try:
                self._open(app)
            except Exception as exc:
                print(f"fixture: {exc}", file=sys.stderr)
                return_code["value"] = 1
                app.quit()

        def _open(self, app) -> None:
            display = Gdk.Display.get_default()
            if display is None:
                raise RuntimeError("no display")
            monitor = _primary_monitor(display)
            if monitor is None:
                raise RuntimeError("no monitor")
            geometry = monitor.get_geometry()
            screen_w, screen_h = int(geometry.width), int(geometry.height)
            scale = _monitor_scale(monitor)
            targets = generate_layout(args.layout_seed, screen_w, screen_h)
            # The layout file is ground truth for the harness. Write it before
            # the window is shown so a reader never races the first frame.
            write_layout_file(args.layout_out, args.layout_seed, screen_w, screen_h, scale, targets)
            log_fp["fp"] = open(args.click_log, "a", encoding="utf-8")

            hit_ids: set[str] = set()
            area = Gtk.DrawingArea()
            area.set_can_target(True)
            area.set_focusable(False)
            area.set_hexpand(True)
            area.set_vexpand(True)
            area.set_halign(Gtk.Align.FILL)
            area.set_valign(Gtk.Align.FILL)
            area.set_margin_top(0)
            area.set_margin_bottom(0)
            area.set_margin_start(0)
            area.set_margin_end(0)
            area.set_draw_func(lambda widget, cr, width, height: paint_fixture(
                cr, width, height, targets, hit_ids))

            gesture = Gtk.GestureClick()
            gesture.set_button(1)
            gesture.set_propagation_phase(Gtk.PropagationPhase.BUBBLE)

            def on_pressed(_gesture, _n_press, x, y) -> None:
                px, py = float(x), float(y)
                target_id = find_target(targets, px, py)
                changed = False
                if target_id is not None and target_id not in hit_ids:
                    hit_ids.add(target_id)
                    changed = True
                append_log({"t": time.monotonic(), "x": px, "y": py, "target": target_id})
                if changed:
                    area.queue_draw()

            gesture.connect("pressed", on_pressed)
            area.add_controller(gesture)

            window = Gtk.ApplicationWindow(application=app)
            window.set_decorated(False)
            window.set_titlebar(None)
            window.set_show_menubar(False)
            window.set_default_size(screen_w, screen_h)
            window.set_child(area)
            app._css_provider = _css_provider()
            Gtk.StyleContext.add_provider_for_display(
                display, app._css_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER,
            )

            if args.control is not None:
                control_path = Path(args.control)

                def poll_control() -> bool:
                    try:
                        _apply_reset(control_path, hit_ids, area, append_log)
                    except Exception as exc:
                        print(f"fixture control: {exc}", file=sys.stderr)
                    return True

                sources["control"] = GLib.timeout_add(_POLL_MS, poll_control)

            def on_close(*_args) -> bool:
                app.quit()
                return False

            window.connect("close-request", on_close)
            window.fullscreen_on_monitor(monitor)
            window.present()

    app = FixtureApp()

    def on_sigterm() -> bool:
        app.quit()
        return False

    # Hold a reference so the callback stays alive for the life of the process.
    app._on_sigterm = on_sigterm  # type: ignore[attr-defined]
    GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, on_sigterm)
    status = app.run([sys.argv[0]])
    if return_code["value"] != 0:
        return return_code["value"]
    return int(status or 0)


def _apply_reset(path: Path, hit_ids: set[str], area, append_log) -> None:
    if not path.is_file():
        return
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return
    if "reset" not in text:
        return
    hit_ids.clear()
    area.queue_draw()
    try:
        path.unlink()
    except OSError:
        pass
    append_log({"t": time.monotonic(), "event": "reset"})


def _css_provider():
    from gi.repository import Gtk

    provider = Gtk.CssProvider()
    provider.load_from_data(
        b"""
        window, drawingarea {
          background-color: #808080;
          margin: 0;
          padding: 0;
          border: none;
          box-shadow: none;
          outline: none;
          border-radius: 0;
        }
        """
    )
    return provider


def _monitor_scale(monitor) -> float:
    getter = getattr(monitor, "get_scale", None)
    if getter is not None:
        return float(getter())
    return float(monitor.get_scale_factor())


def _primary_monitor(display):
    model = display.get_monitors()
    monitors = [model.get_item(index) for index in range(model.get_n_items())]
    if not monitors:
        return None
    origin = _mutter_primary_origin()
    if origin is not None:
        for monitor in monitors:
            geometry = monitor.get_geometry()
            if (int(geometry.x), int(geometry.y)) == origin:
                return monitor
    for monitor in monitors:
        geometry = monitor.get_geometry()
        if geometry.x == 0 and geometry.y == 0:
            return monitor
    return monitors[0]


def _mutter_primary_origin() -> tuple[int, int] | None:
    """Logical origin of Mutter's primary monitor, used only to pick which Gdk monitor."""
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio

        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        proxy = Gio.DBusProxy.new_sync(
            bus, Gio.DBusProxyFlags.NONE, None,
            "org.gnome.Mutter.DisplayConfig",
            "/org/gnome/Mutter/DisplayConfig",
            "org.gnome.Mutter.DisplayConfig", None)
        _serial, _monitors, logical, _props = proxy.call_sync(
            "GetCurrentState", None, Gio.DBusCallFlags.NONE, 3000, None).unpack()
        chosen = None
        for x, y, _scale, _transform, primary, _mons, _props in logical:
            if primary or chosen is None:
                chosen = (int(x), int(y))
            if primary:
                break
        return chosen
    except Exception:
        return None


if __name__ == "__main__":
    sys.exit(main())
