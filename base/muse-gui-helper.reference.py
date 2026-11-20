#!/usr/bin/python3
"""User-session GUI helper for Muse gateway v2 (screenshot/input/a11y/windows/find)."""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import signal
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone


RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
SOCK_DIR = RUNTIME / "muse-gui"
SOCK_PATH = SOCK_DIR / "helper.sock"
ENABLED = Path.home() / ".config/muse-gui/enabled"
AUDIT = Path.home() / ".local/state/muse-gui/audit.jsonl"
YDOTOOL_SOCKET = RUNTIME / ".ydotool_socket"
MAX_LINE = 16 * 1024 * 1024
MAX_ACTIONS = 64
LIMITS_PATH = Path.home() / ".config/muse-gui/limits.json"
DEFAULT_SHOT_LIMIT = 10
DEFAULT_SHOT_WINDOW = 60.0
DESKTOP_MAP = {
    "grok-bot": "grok-bot.desktop",
    "grok bot": "grok-bot.desktop",
    "grok": "grok-bot.desktop",
    "chrome": "google-chrome.desktop",
    "google chrome": "google-chrome.desktop",
    "google-chrome": "google-chrome.desktop",
    "code": "code.desktop",
    "vscode": "code.desktop",
    "vs code": "code.desktop",
    "visual studio code": "code.desktop",
    "ptyxis": "org.gnome.Ptyxis.desktop",
    "terminal": "org.gnome.Ptyxis.desktop",
}


class HelperError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        self.message = message
        super().__init__(message)


def require_enabled() -> None:
    if not ENABLED.is_file():
        raise HelperError(403, "gui disabled (create ~/.config/muse-gui/enabled to enable)")


def audit(event: dict) -> None:
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    event = {"time": datetime.now(timezone.utc).isoformat(), **event}
    with open(AUDIT, "a", encoding="utf-8") as stream:
        stream.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")


def png_size(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise HelperError(500, "invalid png")
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    return width, height


def scale_png(data: bytes, scale: float) -> tuple[bytes, int, int, float]:
    width, height = png_size(data)
    if scale is None:
        scale = 1.0
    if type(scale) not in (int, float) or not 0.1 <= float(scale) <= 1.0:
        raise HelperError(400, "scale must be between 0.1 and 1.0")
    scale = float(scale)
    if abs(scale - 1.0) < 1e-6:
        return data, width, height, 1.0
    try:
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(data))
        new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
        img = img.resize(new_size, Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        out = buf.getvalue()
        return out, new_size[0], new_size[1], scale
    except Exception:
        # No Pillow: return original; client still gets real dimensions + requested scale hint.
        return data, width, height, 1.0



def screenshot_shell(path: Path) -> None:
    cmd = [
        "gdbus", "call", "--session",
        "--dest", "org.gnome.Shell.Screenshot",
        "--object-path", "/org/gnome/Shell/Screenshot",
        "--method", "org.gnome.Shell.Screenshot.Screenshot",
        "false", "false", str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0 or not path.is_file() or path.stat().st_size < 32:
        raise HelperError(503, f"shell screenshot failed: {(proc.stderr or proc.stdout)[:200]}")


def screenshot_portal(path: Path) -> None:
    """Capture via xdg-desktop-portal Screenshot (GNOME 50 blocks Shell.Screenshot)."""
    import urllib.parse
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib

    loop = GLib.MainLoop()
    result: dict = {}
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    proxy = Gio.DBusProxy.new_sync(
        bus, Gio.DBusProxyFlags.NONE, None,
        "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.Screenshot", None,
    )

    def on_response(_conn, _sender, _path, _iface, _signal, params):
        response, results = params.unpack()
        result["code"] = response
        result["results"] = dict(results)
        loop.quit()

    token = "musegw" + str(os.getpid()) + str(int(time.time() * 1000) % 100000)
    sender = bus.get_unique_name().replace(":", "").replace(".", "_")
    request_path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"
    bus.signal_subscribe(
        None, "org.freedesktop.portal.Request", "Response", request_path,
        None, Gio.DBusSignalFlags.NONE, on_response,
    )
    opts = {
        "interactive": GLib.Variant("b", False),
        "handle_token": GLib.Variant("s", token),
    }
    proxy.call_sync("Screenshot", GLib.Variant("(sa{sv})", ("", opts)), Gio.DBusCallFlags.NONE, 60000, None)
    GLib.timeout_add_seconds(60, lambda: (loop.quit(), False)[1])
    loop.run()
    if result.get("code") != 0:
        raise HelperError(
            503,
            "portal screenshot denied/cancelled; run user-setup.sh or allow Screen Capture in Settings",
        )
    uri = result.get("results", {}).get("uri")
    if not isinstance(uri, str) or not uri.startswith("file://"):
        raise HelperError(503, "portal screenshot missing file uri")
    src = Path(urllib.parse.unquote(uri[7:]))
    if not src.is_file():
        raise HelperError(503, "portal screenshot file missing")
    path.write_bytes(src.read_bytes())
    try:
        src.unlink()
    except OSError:
        pass


def ensure_screenshot_permission() -> None:
    """Best-effort: grant host-app screenshot permission in the portal store."""
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        store = Gio.DBusProxy.new_sync(
            bus, Gio.DBusProxyFlags.NONE, None,
            "org.freedesktop.impl.portal.PermissionStore",
            "/org/freedesktop/impl/portal/PermissionStore",
            "org.freedesktop.impl.portal.PermissionStore", None,
        )
        # Host apps use empty app-id; item id is also empty in current GNOME portal.
        store.call_sync(
            "SetPermission",
            GLib.Variant("(sbssas)", ("screenshot", True, "", "", ["yes"])),
            Gio.DBusCallFlags.NONE, 5000, None,
        )
    except Exception:
        pass


def _validate_region(region: object, phys_w: int, phys_h: int) -> tuple[int, int, int, int]:
    if not isinstance(region, dict):
        raise HelperError(400, "region must be an object with x, y, w, h")
    vals = []
    for key in ("x", "y", "w", "h"):
        v = region.get(key)
        if type(v) not in (int, float):
            raise HelperError(400, f"region.{key} must be a number")
        vals.append(int(v))
    x, y, w, h = vals
    if w <= 0 or h <= 0:
        raise HelperError(400, "region w/h must be positive")
    x = min(max(x, 0), phys_w - 1)
    y = min(max(y, 0), phys_h - 1)
    w = min(w, phys_w - x)
    h = min(h, phys_h - y)
    return x, y, w, h


def crop_png(data: bytes, x: int, y: int, w: int, h: int) -> bytes:
    try:
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(data))
        img = img.crop((x, y, x + w, y + h))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception as exc:
        raise HelperError(500, f"region crop failed: {type(exc).__name__}")


def do_screenshot(scale: float = 1.0, region: object = None) -> dict:
    require_enabled()
    check_screenshot_rate()
    ensure_screenshot_permission()
    last_err: Exception | None = None
    for attempt in range(2):
        with tempfile.NamedTemporaryFile(prefix="muse-shot-", suffix=".png", delete=False) as tmp:
            path = Path(tmp.name)
        try:
            method = "portal"
            try:
                screenshot_shell(path)
                method = "shell"
            except HelperError:
                screenshot_portal(path)
                method = "portal"
            data = path.read_bytes()
            if len(data) < 32:
                raise HelperError(503, "screenshot too small")
            phys_w, phys_h = png_size(data)
            if region is not None:
                rx, ry, rw, rh = _validate_region(region, phys_w, phys_h)
                out = crop_png(data, rx, ry, rw, rh)
                audit({"op": "screenshot", "method": method, "width": rw, "height": rh,
                       "physical_width": phys_w, "physical_height": phys_h,
                       "bytes": len(out), "attempt": attempt + 1,
                       "region": {"x": rx, "y": ry, "w": rw, "h": rh}})
                return {
                    "png_base64": base64.b64encode(out).decode("ascii"),
                    "width": rw,
                    "height": rh,
                    "scale": 1.0,
                    "physical_width": phys_w,
                    "physical_height": phys_h,
                    "method": method,
                    "region": {"x": rx, "y": ry, "w": rw, "h": rh},
                }
            out, width, height, used_scale = scale_png(data, scale)
            audit({"op": "screenshot", "method": method, "width": width, "height": height,
                   "physical_width": phys_w, "physical_height": phys_h,
                   "bytes": len(out), "attempt": attempt + 1})
            return {
                "png_base64": base64.b64encode(out).decode("ascii"),
                "width": width,
                "height": height,
                "scale": used_scale,
                "physical_width": phys_w,
                "physical_height": phys_h,
                "method": method,
            }
        except Exception as exc:
            last_err = exc
            time.sleep(0.35)
        finally:
            try:
                path.unlink()
            except FileNotFoundError:
                pass
    if isinstance(last_err, HelperError):
        raise last_err
    raise HelperError(503, f"screenshot failed: {type(last_err).__name__}: {last_err}")


def ydotool_env() -> dict[str, str]:
    env = os.environ.copy()
    env["YDOTOOL_SOCKET"] = str(YDOTOOL_SOCKET)
    return env


def ydotool(args: list[str], timeout: float = 10.0) -> None:
    cmd = ["ydotool", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=ydotool_env())
    if proc.returncode != 0:
        raise HelperError(503, f"ydotool failed: {(proc.stderr or proc.stdout or 'error')[:200]}")


# Last screenshot pixel size for coordinate mapping (screenshot space -> logical screen).
# Portal PNG is physical pixels; ydotool --absolute needs logical coords (Mutter scale).
_LAST_SHOT = {
    "width": None,
    "height": None,
    "scale": 1.0,
    "physical_width": None,
    "physical_height": None,
}
_LAST_LOCK = threading.Lock()
_POINTER_SYNC = {"at": 0.0, "flat_saved": None, "x": None, "y": None}
_POINTER_LOCK = threading.Lock()
_SHOT_TIMES: list[float] = []
_SHOT_LOCK = threading.Lock()
_FIND_CACHE: dict = {"matches": [], "at": 0.0}
_FIND_LOCK = threading.Lock()


def get_primary_logical_geometry() -> tuple[int, int, int, int, float]:
    """Return (x, y, logical_w, logical_h, scale) for the primary logical monitor via Mutter."""
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        proxy = Gio.DBusProxy.new_sync(
            bus, Gio.DBusProxyFlags.NONE, None,
            "org.gnome.Mutter.DisplayConfig",
            "/org/gnome/Mutter/DisplayConfig",
            "org.gnome.Mutter.DisplayConfig", None,
        )
        res = proxy.call_sync("GetCurrentState", None, Gio.DBusCallFlags.NONE, 5000, None)
        _serial, _monitors, logical_monitors, _props = res.unpack()
        primary = None
        for lm in logical_monitors:
            x, y, scale, _transform, is_primary, _mons, _lprops = lm
            entry = (int(x), int(y), float(scale), bool(is_primary))
            if is_primary:
                primary = entry
                break
            if primary is None:
                primary = entry
        if primary is None:
            raise RuntimeError("no logical monitors")
        lx, ly, scale, _ = primary
        # Physical size of the mode currently used on that connector (fallback 2560x1440).
        phys_w, phys_h = 2560, 1440
        with _LAST_LOCK:
            pw = _LAST_SHOT.get("physical_width")
            ph = _LAST_SHOT.get("physical_height")
            if isinstance(pw, int) and isinstance(ph, int) and pw > 0 and ph > 0:
                phys_w, phys_h = pw, ph
        # Also try matching connector mode size from monitors list when available.
        try:
            for m in _monitors:
                _conn, modes, _mprops = m
                for mode in modes:
                    mid, w, h, _refresh, _ms, _scales, modeprops = mode
                    if modeprops.get("is-current"):
                        # Prefer current mode of any monitor that participates; physical PNG
                        # from portal is usually the union/primary framebuffer size.
                        if int(w) >= phys_w // 2:
                            phys_w, phys_h = int(w), int(h)
                            break
        except Exception:
            pass
        if scale <= 0:
            scale = 1.0
        log_w = max(1, int(round(phys_w / scale)))
        log_h = max(1, int(round(phys_h / scale)))
        # Prefer deriving logical size from shot physical size / scale when known.
        with _LAST_LOCK:
            pw = _LAST_SHOT.get("physical_width")
            ph = _LAST_SHOT.get("physical_height")
        if isinstance(pw, int) and isinstance(ph, int) and pw > 0 and ph > 0:
            log_w = max(1, int(round(pw / scale)))
            log_h = max(1, int(round(ph / scale)))
        return lx, ly, log_w, log_h, float(scale)
    except Exception:
        with _LAST_LOCK:
            pw = _LAST_SHOT.get("physical_width") or _LAST_SHOT.get("width")
            ph = _LAST_SHOT.get("physical_height") or _LAST_SHOT.get("height")
            scale = float(_LAST_SHOT.get("scale") or 1.0)
        if isinstance(pw, int) and isinstance(ph, int) and pw > 0 and ph > 0:
            # Assume monitor scale 1 if Mutter unavailable.
            if scale > 0 and scale < 1.0:
                # shot was downscaled; physical unknown precisely — treat pw/ph as shot size
                return 0, 0, int(round(pw / scale)), int(round(ph / scale)), 1.0
            return 0, 0, pw, ph, 1.0
        return 0, 0, 2560, 1440, 1.0


def map_xy(x: float, y: float) -> tuple[int, int]:
    """Map screenshot-pixel coordinates to ydotool logical absolute coordinates."""
    with _LAST_LOCK:
        shot_w = _LAST_SHOT.get("width")
        shot_h = _LAST_SHOT.get("height")
        img_scale = float(_LAST_SHOT.get("scale") or 1.0)
        phys_w = _LAST_SHOT.get("physical_width")
        phys_h = _LAST_SHOT.get("physical_height")
    _lx, _ly, log_w, log_h, mon_scale = get_primary_logical_geometry()
    if isinstance(shot_w, int) and isinstance(shot_h, int) and shot_w > 0 and shot_h > 0:
        # Prefer ratio against actual returned image size (handles any scale).
        logical_x = x * (log_w / float(shot_w))
        logical_y = y * (log_h / float(shot_h))
    else:
        # Fallback: undo image scale then monitor scale.
        if img_scale <= 0:
            img_scale = 1.0
        if mon_scale <= 0:
            mon_scale = 1.0
        logical_x = (x / img_scale) / mon_scale
        logical_y = (y / img_scale) / mon_scale
    # Clamp into logical screen
    logical_x = min(max(0, logical_x), max(0, log_w - 1))
    logical_y = min(max(0, logical_y), max(0, log_h - 1))
    return int(round(logical_x)), int(round(logical_y))


def _gsettings_get(schema: str, key: str) -> str | None:
    try:
        proc = subprocess.run(
            ["gsettings", "get", schema, key],
            capture_output=True, text=True, timeout=3,
        )
        if proc.returncode == 0:
            return (proc.stdout or "").strip()
    except Exception:
        return None
    return None


def _gsettings_set(schema: str, key: str, value: str) -> None:
    subprocess.run(["gsettings", "set", schema, key, value], capture_output=True, text=True, timeout=3)


def load_limits() -> tuple[int, float]:
    try:
        if LIMITS_PATH.is_file():
            data = json.loads(LIMITS_PATH.read_text(encoding="utf-8"))
            lim = int(data.get("screenshot_limit", DEFAULT_SHOT_LIMIT))
            win = float(data.get("screenshot_window_sec", DEFAULT_SHOT_WINDOW))
            if 1 <= lim <= 100 and 5.0 <= win <= 600.0:
                return lim, win
    except Exception:
        pass
    return DEFAULT_SHOT_LIMIT, DEFAULT_SHOT_WINDOW


def check_screenshot_rate() -> None:
    lim, win = load_limits()
    now = time.monotonic()
    with _SHOT_LOCK:
        while _SHOT_TIMES and now - _SHOT_TIMES[0] > win:
            _SHOT_TIMES.pop(0)
        if len(_SHOT_TIMES) >= lim:
            oldest = _SHOT_TIMES[0]
            retry_ms = int(max(0.0, win - (now - oldest)) * 1000)
            audit({"op": "rate_limited", "kind": "screenshot", "limit": lim, "window": win})
            raise HelperError(429, f"screenshot_rate_limited retry_after_ms={retry_ms}")
        _SHOT_TIMES.append(now)


def input_readiness() -> tuple[bool, str]:
    """Return (ready, reason). Never restarts ydotool."""
    if not ENABLED.is_file():
        return False, "gui_disabled"
    if subprocess.run(["bash", "-lc", "command -v ydotool"], capture_output=True).returncode != 0:
        return False, "ydotool_missing"
    if not YDOTOOL_SOCKET.exists():
        return False, "socket_missing"
    try:
        active = subprocess.run(
            ["systemctl", "--user", "is-active", "ydotool.service"],
            capture_output=True, text=True, timeout=3,
        )
        if (active.stdout or "").strip() != "active":
            return False, "ydotool_inactive"
    except Exception:
        return False, "ydotool_status_unknown"
    try:
        if not os.access("/dev/uinput", os.W_OK):
            return False, "uinput_not_writable"
    except Exception:
        return False, "uinput_check_failed"
    return True, "ok"


def require_input_ready() -> None:
    ready, reason = input_readiness()
    if not ready:
        raise HelperError(503, f"input_not_ready:{reason}")


def ensure_pointer_synced(force: bool = False) -> None:
    """Calibrate pointer origin WITHOUT restarting ydotoold.
    Drive cursor to (0,0) via relative overshoot and track helper-local coordinates.
    """
    now = time.monotonic()
    with _POINTER_LOCK:
        if not force and _POINTER_SYNC.get("x") is not None and now - float(_POINTER_SYNC.get("at") or 0) < 30.0:
            return
        schema = "org.gnome.desktop.peripherals.mouse"
        if _POINTER_SYNC.get("flat_saved") is None:
            _POINTER_SYNC["flat_saved"] = _gsettings_get(schema, "accel-profile")
        cur = _gsettings_get(schema, "accel-profile")
        if cur != "'flat'" and cur != "flat":
            _gsettings_set(schema, "accel-profile", "flat")
        for _ in range(3):
            try:
                ydotool(["mousemove", "--", "-6000", "-6000"], timeout=5.0)
            except Exception:
                break
        time.sleep(0.05)
        _POINTER_SYNC["x"] = 0
        _POINTER_SYNC["y"] = 0
        _POINTER_SYNC["at"] = time.monotonic()


def _ease_in_out(t: float) -> float:
    if t < 0.5:
        return 2.0 * t * t
    return -1.0 + (4.0 - 2.0 * t) * t


def ydotool_move_abs(x: int, y: int, *, smooth: bool = True) -> None:
    """Move to logical (x,y) using relative deltas; never restarts ydotool."""
    ensure_pointer_synced(False)
    with _POINTER_LOCK:
        cur_x = int(_POINTER_SYNC.get("x") or 0)
        cur_y = int(_POINTER_SYNC.get("y") or 0)
    dx = int(x) - cur_x
    dy = int(y) - cur_y
    if dx == 0 and dy == 0:
        return
    if not smooth or (abs(dx) + abs(dy)) < 8:
        ydotool(["mousemove", "--", str(dx), str(dy)])
    else:
        dist = (dx * dx + dy * dy) ** 0.5
        steps = max(12, min(24, int(dist / 40) + 12))
        duration = min(0.28, max(0.12, dist / 2500.0))
        sleep_each = duration / steps
        prev_fx = prev_fy = 0.0
        for i in range(1, steps + 1):
            t = _ease_in_out(i / steps)
            fx = dx * t
            fy = dy * t
            step_dx = int(round(fx - prev_fx))
            step_dy = int(round(fy - prev_fy))
            prev_fx, prev_fy = fx, fy
            if step_dx or step_dy:
                ydotool(["mousemove", "--", str(step_dx), str(step_dy)])
            if sleep_each > 0:
                time.sleep(sleep_each)
    with _POINTER_LOCK:
        _POINTER_SYNC["x"] = int(x)
        _POINTER_SYNC["y"] = int(y)
        _POINTER_SYNC["at"] = time.monotonic()



KEY_CODES = {
    "esc": 1, "escape": 1,
    "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10, "0": 11,
    "minus": 12, "equal": 13, "backspace": 14, "tab": 15,
    "q": 16, "w": 17, "e": 18, "r": 19, "t": 20, "y": 21, "u": 22, "i": 23, "o": 24, "p": 25,
    "leftbrace": 26, "rightbrace": 27, "enter": 28, "return": 28,
    "a": 30, "s": 31, "d": 32, "f": 33, "g": 34, "h": 35, "j": 36, "k": 37, "l": 38,
    "semicolon": 39, "apostrophe": 40, "grave": 41,
    "z": 44, "x": 45, "c": 46, "v": 47, "b": 48, "n": 49, "m": 50,
    "comma": 51, "dot": 52, "slash": 53, "space": 57,
    "ctrl": 29, "leftctrl": 29, "rightctrl": 97,
    "shift": 42, "leftshift": 42, "rightshift": 54,
    "alt": 56, "leftalt": 56, "rightalt": 100, "altgr": 100,
    "super": 125, "win": 125, "meta": 125, "cmd": 125, "leftmeta": 125, "rightmeta": 126,
    "up": 103, "left": 105, "right": 106, "down": 108,
    "pageup": 104, "pagedown": 109, "home": 102, "end": 107, "insert": 110, "delete": 111,
    "f1": 59, "f2": 60, "f3": 61, "f4": 62, "f5": 63, "f6": 64, "f7": 65, "f8": 66,
    "f9": 67, "f10": 68, "f11": 87, "f12": 88,
    "printscreen": 99, "sysrq": 99, "menu": 139, "compose": 127,
}


def keys_to_ydotool(spec: str) -> list[str]:
    """Translate 'ctrl+c' / 'super+a' or raw '29:1 46:1 46:0 29:0' into ydotool key args."""
    spec = spec.strip()
    tokens = spec.split()
    if tokens and all(tok.count(":") == 1 and tok.split(":")[0].isdigit() and tok.split(":")[1] in ("0", "1")
                      for tok in tokens):
        return tokens
    # Split only on '+'; keep hyphenated names intact (page-up etc. via aliases without hyphen).
    parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
    if not parts:
        raise HelperError(400, "empty keys")
    codes = []
    for name in parts:
        name = name.replace("-", "")  # page-up -> pageup
        if name not in KEY_CODES:
            raise HelperError(400, f"unknown key name: {name}")
        codes.append(KEY_CODES[name])
    seq = []
    for code in codes:
        seq.append(f"{code}:1")
    for code in reversed(codes):
        seq.append(f"{code}:0")
    return seq


def clipboard_get() -> str | None:
    try:
        proc = subprocess.run(["wl-paste", "--no-newline"], capture_output=True, timeout=1)
        if proc.returncode == 0:
            return proc.stdout.decode("utf-8", errors="replace")
    except Exception:
        pass
    return None


def clipboard_set_wl(text: str) -> None:
    # wl-copy often blocks on this host (clipboard manager); keep short timeout.
    proc = subprocess.run(["wl-copy", "--", text], capture_output=True, text=True, timeout=1.5)
    if proc.returncode != 0:
        raise HelperError(503, f"wl-copy failed: {(proc.stderr or '')[:160]}")


def clipboard_set_gtk(text: str) -> None:
    import gi
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, GLib
    display = Gdk.Display.get_default()
    if display is None:
        raise HelperError(503, "no Gdk display for clipboard")
    clip = display.get_clipboard()
    clip.set(text)
    ctx = GLib.MainContext.default()
    deadline = time.time() + 0.45
    while time.time() < deadline:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


def clipboard_set(text: str) -> None:
    try:
        clipboard_set_gtk(text)
        return
    except Exception as gtk_exc:
        try:
            clipboard_set_wl(text)
            return
        except Exception as wl_exc:
            raise HelperError(503, f"clipboard set failed (gtk: {gtk_exc}; wl: {wl_exc})") from wl_exc


def ibus_get_engine() -> str | None:
    try:
        proc = subprocess.run(["ibus", "engine"], capture_output=True, text=True, timeout=3)
        eng = (proc.stdout or "").strip()
        return eng or None
    except Exception:
        return None


def ibus_set_engine(engine: str) -> None:
    # ibus-rime often returns exit status 1 even when the switch succeeds.
    subprocess.run(["ibus", "engine", engine], capture_output=True, text=True, timeout=3)
    time.sleep(0.05)


def type_via_paste(text: str, paste_keys: str = "ctrl+v") -> None:
    previous = clipboard_get()
    clipboard_set(text)
    time.sleep(0.08)
    try:
        ydotool(["key", *keys_to_ydotool(paste_keys)])
        time.sleep(0.08)
    finally:
        if previous is not None:
            try:
                clipboard_set(previous)
            except Exception:
                pass


def type_via_keys_ime_safe(text: str) -> None:
    """Temporarily switch ibus to English xkb, type, restore."""
    previous = ibus_get_engine()
    try:
        if previous and previous != "xkb:us::eng":
            ibus_set_engine("xkb:us::eng")
            time.sleep(0.1)
        ydotool(["type", "--key-delay", "12", text])
        time.sleep(0.05)
    finally:
        if previous and previous != "xkb:us::eng":
            try:
                ibus_set_engine(previous)
            except Exception:
                pass




def do_input(actions: object) -> dict:
    require_enabled()
    require_input_ready()
    if not isinstance(actions, list) or not actions or len(actions) > MAX_ACTIONS:
        raise HelperError(400, "actions must be a non-empty list")
    applied = 0
    for action in actions:
        if not isinstance(action, dict):
            raise HelperError(400, "invalid action")
        kind = action.get("type")
        if kind == "move":
            if type(action.get("x")) not in (int, float) or type(action.get("y")) not in (int, float):
                raise HelperError(400, "move requires x,y")
            x, y = map_xy(float(action["x"]), float(action["y"]))
            smooth = action.get("smooth", True)
            if type(smooth) is not bool:
                raise HelperError(400, "smooth must be bool")
            ydotool_move_abs(x, y, smooth=smooth)
            audit({"op": "input", "type": "move", "x": x, "y": y, "smooth": smooth,
                   "shot_xy": [action["x"], action["y"]]})
        elif kind == "click":
            button = int(action.get("button", 0)) & 0x0F
            # Ensure pointer origin is sane even for click-only (uses current cursor).
            ensure_pointer_synced(False)
            ydotool(["click", hex(0xC0 | button)])
            audit({"op": "input", "type": "click", "button": button})
        elif kind == "double_click":
            button = int(action.get("button", 0)) & 0x0F
            ensure_pointer_synced(False)
            ydotool(["click", "--repeat", "2", "--next-delay", "50", hex(0xC0 | button)])
            audit({"op": "input", "type": "double_click", "button": button})
        elif kind == "right_click":
            ensure_pointer_synced(False)
            ydotool(["click", "0xC1"])
            audit({"op": "input", "type": "right_click"})
        elif kind == "drag":
            for key in ("x1", "y1", "x2", "y2"):
                if type(action.get(key)) not in (int, float):
                    raise HelperError(400, "drag requires x1,y1,x2,y2")
            x1, y1 = map_xy(float(action["x1"]), float(action["y1"]))
            x2, y2 = map_xy(float(action["x2"]), float(action["y2"]))
            smooth = action.get("smooth", True)
            if type(smooth) is not bool:
                raise HelperError(400, "smooth must be bool")
            ydotool_move_abs(x1, y1, smooth=smooth)
            ydotool(["click", "0x40"])  # left down
            ydotool_move_abs(x2, y2, smooth=smooth)
            ydotool(["click", "0x80"])  # left up
            audit({"op": "input", "type": "drag", "x1": x1, "y1": y1, "x2": x2, "y2": y2})
        elif kind == "scroll":
            dx = int(action.get("dx", 0))
            dy = int(action.get("dy", 0))
            method = action.get("method", "wheel")
            if method not in ("wheel", "keys"):
                raise HelperError(400, "scroll method must be wheel|keys")
            repeats = min(max(abs(dy), abs(dx), 1), 20)
            if method == "wheel":
                # ydotool 1.0.4: mousemove --wheel ; positive y = scroll up
                if dy != 0:
                    ydotool(["mousemove", "--wheel", "--", "0", str(dy)])
                if dx != 0:
                    ydotool(["mousemove", "--wheel", "--", str(dx), "0"])
            else:
                if dy > 0:
                    seq = keys_to_ydotool("pageup")
                elif dy < 0:
                    seq = keys_to_ydotool("pagedown")
                elif dx > 0:
                    seq = keys_to_ydotool("right")
                elif dx < 0:
                    seq = keys_to_ydotool("left")
                else:
                    seq = None
                if seq:
                    for _ in range(repeats):
                        ydotool(["key", *seq])
            audit({"op": "input", "type": "scroll", "dx": dx, "dy": dy, "method": method})
        elif kind == "type":
            text = action.get("text")
            if not isinstance(text, str) or len(text) > 4000:
                raise HelperError(400, "type requires text string")
            method = action.get("method", "auto")
            paste_keys = action.get("paste_keys", "ctrl+v")
            if not isinstance(method, str) or method not in ("auto", "paste", "keys", "raw"):
                raise HelperError(400, "type method must be auto|paste|keys|raw")
            if not isinstance(paste_keys, str) or not paste_keys:
                raise HelperError(400, "invalid paste_keys")
            used = method
            if method in ("auto", "paste"):
                try:
                    type_via_paste(text, paste_keys)
                    used = "paste"
                except Exception as paste_exc:
                    if method == "paste":
                        raise
                    type_via_keys_ime_safe(text)
                    used = f"keys(fallback:{type(paste_exc).__name__})"
            elif method == "keys":
                type_via_keys_ime_safe(text)
            else:
                ydotool(["type", text])
            audit({"op": "input", "type": "type", "text_len": len(text), "method": used})
        elif kind == "key":
            keys = action.get("keys")
            if not isinstance(keys, str) or not keys or len(keys) > 200:
                raise HelperError(400, "key requires keys string")
            seq = keys_to_ydotool(keys)
            ydotool(["key", *seq])
            audit({"op": "input", "type": "key", "keys": keys})
        else:
            raise HelperError(400, f"unknown action type: {kind}")
        applied += 1
    return {"applied": applied}


def _atspi_init():
    try:
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
    except Exception as exc:
        raise HelperError(501, f"atspi unavailable: {exc}") from exc
    if Atspi.is_initialized() or Atspi.init() == 0:
        pass
    desktop = Atspi.get_desktop(0)
    if desktop is None:
        raise HelperError(503, "no atspi desktop")
    return Atspi, desktop


def _role_name(acc) -> str:
    try:
        return acc.get_role_name() or ""
    except Exception:
        return ""


def _acc_name(acc) -> str:
    try:
        return acc.get_name() or ""
    except Exception:
        return ""


def _bbox_screen(acc, Atspi):
    try:
        if hasattr(acc, "get_extents"):
            ext = acc.get_extents(Atspi.CoordType.SCREEN)
            return {"x": int(ext.x), "y": int(ext.y), "w": int(ext.width), "h": int(ext.height)}
        comp = acc.get_component_iface()
        if comp is None:
            return None
        ext = comp.get_extents(Atspi.CoordType.SCREEN)
        return {"x": int(ext.x), "y": int(ext.y), "w": int(ext.width), "h": int(ext.height)}
    except Exception:
        return None


def _states(acc, Atspi):
    out = []
    try:
        ss = acc.get_state_set()
        for name in ("ACTIVE", "FOCUSED", "SELECTED", "SHOWING", "VISIBLE", "ENABLED", "EDITABLE", "CHECKED"):
            st = getattr(Atspi.StateType, name, None)
            if st is not None and ss.contains(st):
                out.append(name.lower())
    except Exception:
        pass
    return out


def screen_to_shot(bbox: dict | None) -> dict | None:
    if not bbox:
        return None
    with _LAST_LOCK:
        shot_w = _LAST_SHOT.get("width")
        shot_h = _LAST_SHOT.get("height")
    try:
        _lx, _ly, log_w, log_h, _ms = get_primary_logical_geometry()
    except Exception:
        return None
    if not isinstance(shot_w, int) or not isinstance(shot_h, int) or shot_w <= 0 or shot_h <= 0:
        return None
    if log_w <= 0 or log_h <= 0:
        return None
    sx = bbox["x"] * (shot_w / float(log_w))
    sy = bbox["y"] * (shot_h / float(log_h))
    sw = bbox["w"] * (shot_w / float(log_w))
    sh = bbox["h"] * (shot_h / float(log_h))
    return {"x": int(round(sx)), "y": int(round(sy)), "w": int(round(sw)), "h": int(round(sh))}


def do_a11y(depth: int = 6, limit: int = 200, app: str | None = None,
            name_contains: str | None = None) -> dict:
    require_enabled()
    if type(depth) is not int or not 1 <= depth <= 20:
        raise HelperError(400, "invalid depth")
    if type(limit) is not int or not 1 <= limit <= 2000:
        raise HelperError(400, "invalid limit")
    if app is not None and (not isinstance(app, str) or len(app) > 200):
        raise HelperError(400, "invalid app")
    if name_contains is not None and (not isinstance(name_contains, str) or len(name_contains) > 200):
        raise HelperError(400, "invalid name_contains")
    Atspi, desktop = _atspi_init()

    root = None
    if app:
        app_l = app.lower()
        for i in range(desktop.get_child_count()):
            a = desktop.get_child_at_index(i)
            if a is None:
                continue
            if app_l in (_acc_name(a) or "").lower():
                root = a
                break
        if root is None:
            return {"nodes": [], "count": 0, "app_filter": app, "a11y_empty": True}
    else:
        try:
            for i in range(desktop.get_child_count()):
                a = desktop.get_child_at_index(i)
                if a is None:
                    continue
                for j in range(a.get_child_count()):
                    win = a.get_child_at_index(j)
                    if win is None:
                        continue
                    states = win.get_state_set()
                    if states and states.contains(Atspi.StateType.ACTIVE):
                        root = win
                        break
                if root is not None:
                    break
        except Exception:
            root = None
        if root is None:
            root = desktop

    nodes = []
    needle = (name_contains or "").lower()

    def walk(acc, d: int) -> None:
        if len(nodes) >= limit or acc is None:
            return
        role = _role_name(acc)
        name = _acc_name(acc)[:200]
        if not needle or needle in name.lower():
            nodes.append({
                "role": role,
                "name": name,
                "states": _states(acc, Atspi),
                "bbox": _bbox_screen(acc, Atspi),
                "bbox_shot": screen_to_shot(_bbox_screen(acc, Atspi)),
                "depth": d,
            })
        if d >= depth:
            return
        try:
            count = acc.get_child_count()
        except Exception:
            return
        for i in range(count):
            if len(nodes) >= limit:
                return
            try:
                child = acc.get_child_at_index(i)
            except Exception:
                continue
            walk(child, d + 1)

    walk(root, 0)
    audit({"op": "a11y", "nodes": len(nodes), "depth": depth, "app": app, "name_contains": name_contains})
    return {"nodes": nodes, "count": len(nodes), "a11y_empty": len(nodes) <= 1}


def do_windows() -> dict:
    require_enabled()
    Atspi, desktop = _atspi_init()
    windows = []
    for i in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(i)
        if app is None:
            continue
        app_name = _acc_name(app) or f"app-{i}"
        try:
            n = app.get_child_count()
        except Exception:
            continue
        for j in range(n):
            frame = app.get_child_at_index(j)
            if frame is None:
                continue
            role = _role_name(frame)
            if role not in ("frame", "window", "application"):
                # still include frames; skip tiny fillers
                if role and role not in ("frame", "window"):
                    continue
            title = _acc_name(frame)
            bbox = _bbox_screen(frame, Atspi)
            states = _states(frame, Atspi)
            wid = f"{app_name}:{j}"
            windows.append({
                "id": wid,
                "app": app_name,
                "title": title[:200],
                "role": role,
                "bbox_screen": bbox,
                "bbox_shot": screen_to_shot(bbox),
                "states": states,
                "active": "active" in states,
            })
    audit({"op": "windows", "count": len(windows)})
    return {"windows": windows, "count": len(windows), "coord_space": "last_screenshot_or_screen"}


def _match_windows(windows: list, *, wid=None, title=None, app=None, match="contains") -> list:
    if match not in ("exact", "contains", "regex"):
        raise HelperError(400, "match must be exact|contains|regex")
    import re as _re
    out = []
    for w in windows:
        ok = True
        if wid is not None:
            ok = ok and (w["id"] == wid)
        if app is not None:
            a = (w.get("app") or "")
            if match == "exact":
                ok = ok and a.lower() == app.lower()
            elif match == "contains":
                ok = ok and app.lower() in a.lower()
            else:
                ok = ok and bool(_re.search(app, a, _re.I))
        if title is not None:
            t = (w.get("title") or "")
            if match == "exact":
                ok = ok and t == title
            elif match == "contains":
                ok = ok and title.lower() in t.lower()
            else:
                ok = ok and bool(_re.search(title, t, _re.I))
        if ok:
            out.append(w)
    return out


def do_windows_activate(wid=None, title=None, app=None, match="contains") -> dict:
    require_enabled()
    if wid is None and title is None and app is None:
        raise HelperError(400, "need id, title, or app")
    Atspi, desktop = _atspi_init()
    listing = do_windows()
    matches = _match_windows(listing["windows"], wid=wid, title=title, app=app, match=match)
    if not matches:
        raise HelperError(404, "window not found")
    if len(matches) > 1 and wid is None:
        return {"status": "ambiguous", "candidates": matches[:10], "activated": False}
    target = matches[0]
    # Locate live accessible and activate
    activated = False
    method = None
    app_name, _, idx_s = target["id"].rpartition(":")
    try:
        idx = int(idx_s)
    except ValueError:
        idx = -1
    for i in range(desktop.get_child_count()):
        a = desktop.get_child_at_index(i)
        if a is None:
            continue
        if (_acc_name(a) or "") != target["app"]:
            continue
        if idx < 0 or idx >= a.get_child_count():
            continue
        frame = a.get_child_at_index(idx)
        if frame is None:
            continue
        try:
            if hasattr(frame, "grab_focus") and frame.grab_focus():
                activated = True
                method = "grab_focus"
        except Exception:
            pass
        if not activated:
            try:
                nact = frame.get_n_actions() if hasattr(frame, "get_n_actions") else 0
                for ai in range(nact or 0):
                    if (frame.get_action_name(ai) or "") == "doDefault":
                        frame.do_action(ai)
                        activated = True
                        method = "doDefault"
                        break
            except Exception:
                pass
        if not activated:
            # Fallback: click center of frame in logical coords
            bbox = target.get("bbox_screen")
            if bbox and bbox.get("w", 0) > 0 and bbox.get("h", 0) > 0:
                require_input_ready()
                cx = int(bbox["x"] + bbox["w"] / 2)
                cy = int(bbox["y"] + min(24, max(8, bbox["h"] // 10)))  # near title bar
                ydotool_move_abs(cx, cy, smooth=True)
                ydotool(["click", "0xC0"])
                activated = True
                method = "click_titlebar"
        break
    # Optional FocusApp by desktop id
    if not activated and target.get("app"):
        desk = DESKTOP_MAP.get(target["app"].lower())
        if desk:
            try:
                subprocess.run(
                    ["gdbus", "call", "--session", "--dest", "org.gnome.Shell",
                     "--object-path", "/org/gnome/Shell",
                     "--method", "org.gnome.Shell.FocusApp", desk],
                    capture_output=True, text=True, timeout=5,
                )
                activated = True
                method = "FocusApp"
            except Exception:
                pass
    audit({"op": "windows_activate", "id": target["id"], "method": method, "activated": activated})
    return {"activated": activated, "method": method, "window": target}


def resolve_desktop(desktop: str | None = None, app: str | None = None) -> str:
    if desktop:
        name = desktop.strip()
        if not name.endswith(".desktop"):
            name = name + ".desktop"
        if "/" in name or ".." in name or len(name) > 120:
            raise HelperError(400, "invalid desktop")
        return name
    if app:
        key = app.strip().lower()
        if key in DESKTOP_MAP:
            return DESKTOP_MAP[key]
        # fuzzy
        for k, v in DESKTOP_MAP.items():
            if key in k or k in key:
                return v
        raise HelperError(404, f"unknown app mapping: {app}")
    raise HelperError(400, "need desktop or app")


def do_launch(desktop: str | None = None, app: str | None = None, wait_sec: float = 8.0) -> dict:
    require_enabled()
    desk = resolve_desktop(desktop, app)
    # Prefer gtk-launch with basename without checking path traversal
    base = desk.removesuffix(".desktop")
    proc = subprocess.run(["gtk-launch", base], capture_output=True, text=True, timeout=15)
    if proc.returncode != 0:
        # fallback gio
        # search desktop file
        candidates = [
            Path.home() / ".local/share/applications" / desk,
            Path("/usr/share/applications") / desk,
        ]
        path = next((p for p in candidates if p.is_file()), None)
        if path is None:
            raise HelperError(404, f"desktop not found: {desk}")
        proc = subprocess.run(["gio", "launch", str(path)], capture_output=True, text=True, timeout=15)
        if proc.returncode != 0:
            raise HelperError(503, f"launch failed: {(proc.stderr or proc.stdout or '')[:200]}")
    appeared = None
    deadline = time.monotonic() + max(0.5, min(float(wait_sec), 30.0))
    needle = base.lower().replace(".desktop", "")
    while time.monotonic() < deadline:
        try:
            wins = do_windows()["windows"]
            for w in wins:
                if needle in (w.get("app") or "").lower() or needle in (w.get("title") or "").lower():
                    appeared = w
                    break
            if appeared:
                break
        except Exception:
            pass
        time.sleep(0.4)
    audit({"op": "launch", "desktop": desk, "appeared": bool(appeared)})
    return {"launched": True, "desktop": desk, "window": appeared}


def do_find(name: str | None = None, name_contains: str | None = None, role: str | None = None,
            app: str | None = None, limit: int = 20) -> dict:
    require_enabled()
    if name is None and name_contains is None:
        raise HelperError(400, "need name or name_contains")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise HelperError(400, "invalid limit")
    Atspi, desktop = _atspi_init()
    needle = (name or name_contains or "")
    needle_l = needle.lower()
    exact = name is not None and name_contains is None
    matches = []
    a11y_nodes_seen = 0

    def walk(acc, d: int, app_name: str) -> None:
        nonlocal a11y_nodes_seen
        if len(matches) >= limit or acc is None or d > 16:
            return
        a11y_nodes_seen += 1
        r = _role_name(acc)
        n = _acc_name(acc)
        if role and r != role:
            pass
        else:
            hit = False
            if exact:
                hit = n == name
            else:
                hit = needle_l in (n or "").lower()
            if hit and n:
                bbox = _bbox_screen(acc, Atspi)
                matches.append({
                    "id": f"{app_name}:{d}:{len(matches)}:{r}",
                    "app": app_name,
                    "name": (n or "")[:200],
                    "role": r,
                    "bbox_screen": bbox,
                    "bbox_shot": screen_to_shot(bbox),
                    "states": _states(acc, Atspi),
                })
        try:
            count = acc.get_child_count()
        except Exception:
            return
        for i in range(min(count, 200)):
            if len(matches) >= limit:
                return
            try:
                child = acc.get_child_at_index(i)
            except Exception:
                continue
            walk(child, d + 1, app_name)

    for i in range(desktop.get_child_count()):
        a = desktop.get_child_at_index(i)
        if a is None:
            continue
        an = _acc_name(a) or f"app-{i}"
        if app and app.lower() not in an.lower():
            continue
        walk(a, 0, an)

    empty = a11y_nodes_seen <= 2 or (app and a11y_nodes_seen <= 2)
    with _FIND_LOCK:
        _FIND_CACHE["matches"] = list(matches)
        _FIND_CACHE["at"] = time.monotonic()
    audit({"op": "find", "matches": len(matches), "app": app, "role": role})
    return {
        "matches": matches,
        "count": len(matches),
        "a11y_empty": empty and len(matches) == 0,
        "hint": ("app may need --force-renderer-accessibility relaunch"
                 if empty and len(matches) == 0 else None),
    }


def do_click_element(name: str | None = None, name_contains: str | None = None,
                     role: str | None = None, app: str | None = None,
                     match_index: int | None = None, button: int = 0) -> dict:
    raise HelperError(501, "click_element disabled: AT-SPI element coordinates are "
                           "window-relative on Wayland and were clicked as screen "
                           "coordinates (fake success). Use screenshot aiming or keyboard.")


def do_act_and_screenshot(actions: object, scale: float = 0.5, settle_ms: int = 300) -> dict:
    require_enabled()
    if type(settle_ms) is not int or not 0 <= settle_ms <= 5000:
        raise HelperError(400, "invalid settle_ms")
    input_result = do_input(actions)
    if settle_ms:
        time.sleep(settle_ms / 1000.0)
    shot = do_screenshot(scale)
    with _LAST_LOCK:
        _LAST_SHOT["width"] = shot["width"]
        _LAST_SHOT["height"] = shot["height"]
        _LAST_SHOT["scale"] = shot["scale"]
        _LAST_SHOT["physical_width"] = shot.get("physical_width")
        _LAST_SHOT["physical_height"] = shot.get("physical_height")
    return {"input": input_result, "screenshot": shot}


def do_status() -> dict:
    enabled = ENABLED.is_file()
    ydotool_bin = bool(subprocess.run(["bash", "-lc", "command -v ydotool"], capture_output=True).returncode == 0)
    socket_ok = YDOTOOL_SOCKET.exists()
    ready, reason = input_readiness()
    ydotool_active = False
    try:
        ydotool_active = (subprocess.run(
            ["systemctl", "--user", "is-active", "ydotool.service"],
            capture_output=True, text=True, timeout=3,
        ).stdout or "").strip() == "active"
    except Exception:
        pass
    uinput_writable = False
    try:
        uinput_writable = os.access("/dev/uinput", os.W_OK)
    except Exception:
        pass
    try:
        lx, ly, lw, lh, mscale = get_primary_logical_geometry()
        geometry = {"x": lx, "y": ly, "logical_width": lw, "logical_height": lh, "monitor_scale": mscale}
    except Exception as exc:
        geometry = {"error": f"{type(exc).__name__}: {exc}"[:120]}
    with _LAST_LOCK:
        last_shot = dict(_LAST_SHOT)
    lim, win = load_limits()
    with _SHOT_LOCK:
        recent = len(_SHOT_TIMES)
    with _POINTER_LOCK:
        ptr = {"x": _POINTER_SYNC.get("x"), "y": _POINTER_SYNC.get("y")}
    return {
        "enabled": enabled,
        "enabled_path": str(ENABLED),
        "ydotool": ydotool_bin,
        "ydotool_socket": socket_ok,
        "ydotool_active": ydotool_active,
        "uinput_writable": uinput_writable,
        "input_ready": ready,
        "input_reason": reason,
        "wayland_display": os.environ.get("WAYLAND_DISPLAY"),
        "session_type": os.environ.get("XDG_SESSION_TYPE"),
        "helper_pid": os.getpid(),
        "geometry": geometry,
        "last_shot": last_shot,
        "pointer": ptr,
        "screenshot_rate": {"limit": lim, "window_sec": win, "recent": recent},
        "version": 2,
    }


class HelperServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, address: str):
        Path(address).parent.mkdir(parents=True, exist_ok=True)
        try:
            os.unlink(address)
        except FileNotFoundError:
            pass
        super().__init__(address, HelperHandler)
        os.chmod(address, 0o600)


class HelperHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(180)
        sent = False
        line = self.rfile.readline(MAX_LINE + 1)
        if not line or len(line) > MAX_LINE or not line.endswith(b"\n"):
            self._send({"status": 413, "error": "invalid request size"})
            return
        try:
            request = json.loads(line)
            if not isinstance(request, dict):
                raise HelperError(400, "JSON object required")
            op = request.get("op")
            if op == "screenshot":
                result = do_screenshot(request.get("scale", 1.0), request.get("region"))
                if result.get("region"):
                    self._send({"status": 200, "result": result})
                    sent = True
                    return
                with _LAST_LOCK:
                    _LAST_SHOT["width"] = result["width"]
                    _LAST_SHOT["height"] = result["height"]
                    _LAST_SHOT["scale"] = result["scale"]
                    _LAST_SHOT["physical_width"] = result.get("physical_width")
                    _LAST_SHOT["physical_height"] = result.get("physical_height")
            elif op == "input":
                result = do_input(request.get("actions"))
            elif op == "a11y":
                result = do_a11y(
                    request.get("depth", 6), request.get("limit", 200),
                    app=request.get("app"), name_contains=request.get("name_contains"),
                )
            elif op == "status":
                result = do_status()
            elif op == "windows":
                result = do_windows()
            elif op == "windows_activate":
                result = do_windows_activate(
                    wid=request.get("id"), title=request.get("title"),
                    app=request.get("app"), match=request.get("match", "contains"),
                )
            elif op == "launch":
                result = do_launch(
                    desktop=request.get("desktop"), app=request.get("app"),
                    wait_sec=float(request.get("wait_sec", 8.0)),
                )
            elif op == "find":
                result = do_find(
                    name=request.get("name"), name_contains=request.get("name_contains"),
                    role=request.get("role"), app=request.get("app"),
                    limit=int(request.get("limit", 20)),
                )
            elif op == "click_element":
                result = do_click_element(
                    name=request.get("name"), name_contains=request.get("name_contains"),
                    role=request.get("role"), app=request.get("app"),
                    match_index=request.get("match_index"),
                    button=int(request.get("button", 0)),
                )
            elif op == "act_and_screenshot":
                result = do_act_and_screenshot(
                    request.get("actions"),
                    scale=request.get("scale", 0.5),
                    settle_ms=int(request.get("settle_ms", 300)),
                )
            else:
                raise HelperError(404, "unknown operation")
            self._send({"status": 200, "result": result})
            sent = True
        except HelperError as exc:
            if not sent:
                self._send({"status": exc.status, "error": exc.message})
        except Exception as exc:
            if not sent:
                self._send({"status": 500, "error": type(exc).__name__ + ": " + str(exc)[:200]})

    def _send(self, response: dict):
        data = json.dumps(response, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n"
        if len(data) > MAX_LINE:
            data = b'{"status":413,"error":"response too large"}\n'
        self.connection.settimeout(180)
        self.wfile.write(data)
        try:
            self.wfile.flush()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", default=str(SOCK_PATH))
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    with HelperServer(args.socket) as server:
        print(f"muse-gui-helper listening on {args.socket}", flush=True)
        server.serve_forever(poll_interval=0.5)


if __name__ == "__main__":
    main()
