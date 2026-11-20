"""LocalDesktop: screenshots and clicks on this machine's GNOME Wayland session.

Ported in approach (not copied wholesale) from base/muse-gui-helper.reference.py:
- capture through the xdg-desktop-portal Screenshot call (GNOME Shell's own D-Bus call is
  blocked on newer GNOME, so it is only tried first and falls back);
- pointer movement with ydotool relative moves from a known corner, because absolute moves are
  unreliable under Mutter.

v1 assumptions: one monitor (or the primary monitor at the origin), left button only.
Click coordinates are physical screenshot pixels; the physical-to-logical conversion lives here.
"""
from __future__ import annotations

import io
import os
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Optional

from . import coords
from .desktop import DesktopError
from .types import Region, Shot

RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
YDOTOOL_SOCKET = RUNTIME / ".ydotool_socket"
MOUSE_SCHEMA = "org.gnome.desktop.peripherals.mouse"


def _gsettings(*args: str) -> Optional[str]:
    try:
        p = subprocess.run(["gsettings", *args], capture_output=True, text=True, timeout=5)
        return p.stdout.strip() if p.returncode == 0 else None
    except Exception:
        return None


def _gsettings_set(schema: str, key: str, value: str) -> None:
    """Set a gsettings key or fail loudly: a wrong pointer profile would look like a method miss."""
    try:
        p = subprocess.run(["gsettings", "set", schema, key, value], capture_output=True, text=True, timeout=5)
    except Exception as exc:
        raise DesktopError(f"gsettings set {key} failed: {exc}")
    if p.returncode != 0:
        raise DesktopError(f"gsettings set {key} failed: {(p.stderr or p.stdout)[:120]}")


def capture_png(timeout_s: int = 30) -> bytes:
    """Full-screen PNG at physical resolution."""
    with tempfile.TemporaryDirectory(prefix="aim-shot-") as tmp:
        path = Path(tmp) / "shot.png"
        proc = subprocess.run(
            ["gdbus", "call", "--session", "--dest", "org.gnome.Shell.Screenshot",
             "--object-path", "/org/gnome/Shell/Screenshot",
             "--method", "org.gnome.Shell.Screenshot.Screenshot", "false", "false", str(path)],
            capture_output=True, text=True, timeout=timeout_s)
        if proc.returncode == 0 and path.is_file() and path.stat().st_size > 32:
            return path.read_bytes()
        return _portal_png(timeout_s)


def _portal_png(timeout_s: int) -> bytes:
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib

    loop = GLib.MainLoop()
    result: dict = {}
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    proxy = Gio.DBusProxy.new_sync(
        bus, Gio.DBusProxyFlags.NONE, None, "org.freedesktop.portal.Desktop",
        "/org/freedesktop/portal/desktop", "org.freedesktop.portal.Screenshot", None)

    def on_response(_c, _s, _p, _i, _sig, params):
        code, res = params.unpack()
        result["code"], result["res"] = code, dict(res)
        loop.quit()

    token = "aim" + str(os.getpid()) + str(int(time.time() * 1000) % 100000)
    sender = bus.get_unique_name().replace(":", "").replace(".", "_")
    bus.signal_subscribe(None, "org.freedesktop.portal.Request", "Response",
                         f"/org/freedesktop/portal/desktop/request/{sender}/{token}",
                         None, Gio.DBusSignalFlags.NONE, on_response)
    opts = {"interactive": GLib.Variant("b", False), "handle_token": GLib.Variant("s", token)}
    proxy.call_sync("Screenshot", GLib.Variant("(sa{sv})", ("", opts)),
                    Gio.DBusCallFlags.NONE, timeout_s * 1000, None)
    GLib.timeout_add_seconds(timeout_s, lambda: (loop.quit(), False)[1])
    loop.run()
    if result.get("code") != 0:
        raise DesktopError("portal screenshot denied or cancelled")
    uri = result.get("res", {}).get("uri", "")
    if not uri.startswith("file://"):
        raise DesktopError("portal screenshot returned no file")
    src = Path(urllib.parse.unquote(uri[7:]))
    if not src.is_file():
        raise DesktopError("portal screenshot file missing")
    data = src.read_bytes()
    try:
        src.unlink()
    except OSError:
        pass
    return data


def monitor_scale_and_origin() -> tuple:
    """(scale, origin_x, origin_y) of the primary logical monitor from Mutter. Falls back to (1.0, 0, 0)."""
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        proxy = Gio.DBusProxy.new_sync(
            bus, Gio.DBusProxyFlags.NONE, None, "org.gnome.Mutter.DisplayConfig",
            "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig", None)
        _serial, _mons, lms, _props = proxy.call_sync(
            "GetCurrentState", None, Gio.DBusCallFlags.NONE, 5000, None).unpack()
        chosen = None
        for x, y, scale, _tr, primary, _m, _lp in lms:
            if primary or chosen is None:
                chosen = (float(scale) or 1.0, int(x), int(y))
            if primary:
                break
        return chosen or (1.0, 0, 0)
    except Exception:
        return (1.0, 0, 0)


class LocalDesktop:
    def __init__(self, settle_after_move_s: float = 0.05, restore_mouse_profile: bool = True):
        self._settle = settle_after_move_s
        self._restore = restore_mouse_profile
        self._saved_profile: Optional[str] = None
        self._pos: Optional[tuple] = None   # pointer position in logical pixels, known after sync
        self._last_png: Optional[bytes] = None

    # ---- screenshots -------------------------------------------------
    def screenshot(self, scale: float = 1.0, region: Optional[Region] = None) -> Shot:
        from PIL import Image
        try:
            data = capture_png()
            img = Image.open(io.BytesIO(data))
            img.load()
        except DesktopError:
            raise
        except Exception as exc:
            raise DesktopError(f"screenshot failed: {type(exc).__name__}: {exc}")
        pw, ph = img.size
        if region is not None:
            r = coords.clamp_region(region, pw, ph)
            out = img.crop((r.x, r.y, r.x + r.w, r.y + r.h))
            return Shot(_png(out), r.w, r.h, pw, ph, region=r)
        if scale != 1.0:
            w, h = max(1, round(pw * scale)), max(1, round(ph * scale))
            img = img.resize((w, h), Image.LANCZOS)
        return Shot(_png(img), img.width, img.height, pw, ph)

    # ---- input -------------------------------------------------------
    def _ydotool(self, *args: str) -> None:
        env = os.environ.copy()
        env["YDOTOOL_SOCKET"] = str(YDOTOOL_SOCKET)
        p = subprocess.run(["ydotool", *args], capture_output=True, text=True, timeout=10, env=env)
        if p.returncode != 0:
            raise DesktopError(f"ydotool failed: {(p.stderr or p.stdout or 'error')[:200]}")

    def _sync_pointer(self) -> None:
        """Drive the pointer to the top-left corner so relative moves have a known origin.
        Temporarily sets a flat acceleration profile; restored by close()."""
        if self._saved_profile is None:
            self._saved_profile = _gsettings("get", MOUSE_SCHEMA, "accel-profile") or ""
        if self._saved_profile.strip("'") != "flat":
            _gsettings_set(MOUSE_SCHEMA, "accel-profile", "flat")
        for _ in range(3):
            self._ydotool("mousemove", "--", "-8000", "-8000")
        time.sleep(0.05)
        self._pos = (0, 0)

    def click(self, x: int, y: int) -> None:
        scale, ox, oy = monitor_scale_and_origin()
        lx = ox + coords.round_half_up(x / scale)
        ly = oy + coords.round_half_up(y / scale)
        # Re-sync before every click: it costs about 100 ms and removes accumulated drift.
        self._sync_pointer()
        self._ydotool("mousemove", "--", str(lx), str(ly))
        self._pos = (lx, ly)
        time.sleep(self._settle)
        self._ydotool("click", "0xC0")

    def close(self) -> None:
        if self._restore and self._saved_profile:      # never write back an empty value
            try:
                _gsettings_set(MOUSE_SCHEMA, "accel-profile", self._saved_profile)
            except DesktopError:
                pass
        self._saved_profile = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
