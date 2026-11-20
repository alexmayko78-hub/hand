#!/usr/bin/env python3
"""Patch the three gateway files in a staging dir to add region-crop screenshots.

Copies /opt/muse-agent-gateway/{daily_gateway.py,daily_worker.py,muse-gui-helper.py}
into ~/muse-crop-fix/ and applies exact-match replacements. Aborts on any mismatch.
"""
import py_compile
import shutil
import sys
from pathlib import Path

SRC = Path("/opt/muse-agent-gateway")
DST = Path.home() / "muse-crop-fix"
DST.mkdir(exist_ok=True)


def patch(name: str, pairs: list[tuple[str, str]]) -> None:
    src = SRC / name
    dst = DST / name
    text = src.read_text(encoding="utf-8")
    for old, new in pairs:
        if text.count(old) != 1:
            print(f"FAIL {name}: expected exactly 1 occurrence of: {old[:70]!r} (found {text.count(old)})")
            sys.exit(1)
        text = text.replace(old, new)
    dst.write_text(text, encoding="utf-8")
    py_compile.compile(str(dst), doraise=True)
    print(f"OK {name}: {len(pairs)} replacements, compiles")


# ---------- muse-gui-helper.py ----------
helper_pairs = [
    (
        "def do_screenshot(scale: float = 1.0) -> dict:",
        '''def _validate_region(region: object, phys_w: int, phys_h: int) -> tuple[int, int, int, int]:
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


def do_screenshot(scale: float = 1.0, region: object = None) -> dict:''',
    ),
    (
        """            phys_w, phys_h = png_size(data)
            out, width, height, used_scale = scale_png(data, scale)""",
        """            phys_w, phys_h = png_size(data)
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
            out, width, height, used_scale = scale_png(data, scale)""",
    ),
    (
        """            if op == "screenshot":
                result = do_screenshot(request.get("scale", 1.0))
                with _LAST_LOCK:""",
        """            if op == "screenshot":
                result = do_screenshot(request.get("scale", 1.0), request.get("region"))
                if result.get("region"):
                    self._send({"status": 200, "result": result})
                    sent = True
                    continue_sent = True
                    return
                with _LAST_LOCK:""",
    ),
]

# The handler code after _LAST_SHOT update continues normally; the early return above
# skips _LAST_SHOT updates for region shots. But `continue_sent` is unused; remove it.
helper_pairs[2] = (
    helper_pairs[2][0],
    helper_pairs[2][1].replace("                    sent = True\n                    continue_sent = True\n", "                    sent = True\n"),
)

patch("muse-gui-helper.py", helper_pairs)

# ---------- daily_worker.py ----------
patch("daily_worker.py", [
    (
        'result = self.server.gui_call("screenshot", timeout=120.0, scale=request.get("scale", 1.0))',
        'result = self.server.gui_call("screenshot", timeout=120.0, scale=request.get("scale", 1.0), region=request.get("region"))',
    ),
])

# ---------- daily_gateway.py ----------
patch("daily_gateway.py", [
    (
        """            return self._json(200, worker_call(sock, "gui_screenshot", timeout=120.0,
                                               scale=body.get("scale", 1.0)))""",
        """            return self._json(200, worker_call(sock, "gui_screenshot", timeout=120.0,
                                               scale=body.get("scale", 1.0),
                                               region=body.get("region")))""",
    ),
])

print("ALL PATCHED OK ->", DST)
