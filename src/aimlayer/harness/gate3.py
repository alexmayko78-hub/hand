"""Gate 3: unseen apps, tasks written by the owner (W1) and by another AI (T1-T10, 2026-11-22).

  PYTHONPATH=src python3 -m aimlayer.harness.gate3 setup --run-id R     # files, Telegram message, baselines
  PYTHONPATH=src python3 -m aimlayer.harness.gate3 watch --run-id R     # live: evidence at every claim
  PYTHONPATH=src python3 -m aimlayer.harness.gate3 check --run-id R     # automatic checks of the end state
  PYTHONPATH=src python3 -m aimlayer.harness.gate3 restore --run-id R   # Clocks alarms, clipboard

Kiro does not change the layer between seeing these tasks and the end of Muse's run (fairness rule in
docs/24); this file only prepares the start state and reads the results.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

from .hybrid_rig import AUDIT, DONE, FAIL, PRIVATE_ROOT

TEST = Path.home() / "aimlayer-test"
MARK = ".aimlayer-test-folder"
TASK_IDS = ["W1"] + ["T%d" % i for i in range(1, 11)]
JPG_KB = {"a": 10, "b": 30, "c": 50, "d": 70, "e": 90, "f": 110}
TG_TEXT = "订单号：KX-7319-蓝，取货码 4821"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------------------------------------------------------- files

def make_jpg(path: Path, kb: int, seed: int):
    """A small real JPEG padded after its end marker to exactly kb KiB (viewers ignore the tail)."""
    from PIL import Image
    im = Image.new("RGB", (320, 240), ((seed * 50) % 255, 120, 200 - seed * 20))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    data = buf.getvalue()
    path.write_bytes(data + b"\0" * (kb * 1024 - len(data)))


def make_pdf(path: Path):
    """15 pages of searchable text (cairo + Pango); page 9 carries the sentence."""
    import cairo
    import gi
    gi.require_version("Pango", "1.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    surf = cairo.PDFSurface(str(path), 595, 842)
    cr = cairo.Context(surf)
    for page in range(1, 16):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Noto Sans CJK SC 14"))
        lay.set_width(480 * Pango.SCALE)
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
        lines = ["使用手册 第 %d 页" % page, ""] + ["这一段是第 %d 页的普通说明文字，第 %d 行。" % (page, i) for i in range(1, 9)]
        if page == 9:
            lines.insert(6, "蓝色鲸鱼在第七码头")
        lay.set_text("\n".join(lines), -1)
        cr.move_to(60, 60)
        PangoCairo.show_layout(cr, lay)
        cr.show_page()
    surf.finish()


def make_mp4(path: Path, seconds: int = 180):
    subprocess.run(["gst-launch-1.0", "-q", "videotestsrc", "num-buffers=%d" % (seconds * 25), "pattern=ball",
                    "!", "video/x-raw,width=640,height=360,framerate=25/1", "!", "timeoverlay", "font-desc=Sans 28",
                    "!", "x264enc", "speed-preset=ultrafast", "!", "mp4mux", "!", "filesink", "location=%s" % path],
                   check=True, timeout=300)


def make_png(path: Path, w: int, h: int):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), (90, 140, 200))
    d = ImageDraw.Draw(im)
    d.rectangle((0, h * 2 // 3, w, h), fill=(60, 150, 70))
    d.ellipse((w // 10, h // 10, w // 10 + h // 5, h // 10 + h // 5), fill=(250, 220, 80))
    im.save(path)


def setup(run_id: str):
    pdir = PRIVATE_ROOT / run_id
    pdir.mkdir(parents=True, exist_ok=True)
    if not (TEST / MARK).is_file():
        raise SystemExit("~/aimlayer-test is not the test folder")
    for name in ("素材", "大文件", "放大"):
        if (TEST / name).exists():
            raise SystemExit("%s already exists; clean up first" % name)
    (TEST / "素材").mkdir()
    for i, (n, kb) in enumerate(JPG_KB.items()):
        make_jpg(TEST / "素材" / ("%s.jpg" % n), kb, i)
    for n, t in (("01", "苹果"), ("02", "香蕉"), ("03", "樱桃")):
        (TEST / ("%s.txt" % n)).write_text(t + "\n", encoding="utf-8")
    make_pdf(TEST / "手册.pdf")
    make_mp4(TEST / "样品.mp4")
    (TEST / "名单.txt").write_text("delta\nalpha\ncharlie\n\nbravo\nalpha\necho\n", encoding="utf-8")
    make_png(TEST / "风景.png", 1200, 800)
    make_png(TEST / "小图.png", 640, 360)
    (TEST / "放大").mkdir()
    base = {"time": time.time(), "jpg_sha": {n: sha(TEST / "素材" / ("%s.jpg" % n)) for n in JPG_KB},
            "landscape_sha": sha(TEST / "风景.png"),
            "clocks_alarms": _gs_get("alarms"),
            "clipboard": _clip_get()}
    (pdir / "base.json").write_text(json.dumps(base, ensure_ascii=False, indent=1))
    print("files ready in", TEST)
    print("clocks alarms before:", base["clocks_alarms"])


def _gs_get(key):
    return subprocess.run(["gsettings", "get", "org.gnome.clocks", key], capture_output=True, text=True).stdout.strip()


def _clip_get():
    try:
        return subprocess.run(["/usr/bin/wl-paste", "--no-newline"], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return None


# ---------------------------------------------------------------- live evidence

def watch(run_id: str, timeout_s: float):
    """At every claim key: a screenshot and the AT-SPI text of Calculator, VLC and Clocks."""
    from ..a11y import AtspiBackend
    from ..cleanup import _walk
    from ..local_desktop import LocalDesktop
    pdir = PRIVATE_ROOT / run_id
    (pdir / "evidence").mkdir(parents=True, exist_ok=True)
    be, desk = AtspiBackend(), LocalDesktop()
    t0, seen, n = time.time(), 0, 0
    print("%s watching for claims" % time.strftime("%H:%M:%S"), flush=True)
    while n < len(TASK_IDS) and time.time() < t0 + timeout_s:
        time.sleep(0.5)
        rows = [json.loads(l) for l in AUDIT.read_text(encoding="utf-8").splitlines() if l.strip()]
        rows = [r for r in rows if datetime.fromisoformat(r["time"]).timestamp() >= t0]
        for r in rows[seen:]:
            if r.get("op") == "input" and r.get("type") == "key" and r.get("keys") in (DONE, FAIL):
                tid = TASK_IDS[n]
                n += 1
                try:
                    (pdir / "evidence" / ("%s-claim.png" % tid)).write_bytes(desk.screenshot(scale=0.5).png)
                except Exception as e:
                    print("screenshot failed:", e)
                texts = {}
                for a in be.apps():
                    an = be.name(a)
                    if any(x in an.lower() for x in ("calculator", "vlc", "clocks")):
                        texts[an] = [(role, be.name(h), be.text(h)) for w in be.children(a)
                                     for h, role in _walk(be, w, 2000) if be.name(h) or be.text(h)]
                (pdir / "evidence" / ("%s-atspi.json" % tid)).write_text(json.dumps(texts, ensure_ascii=False))
                print("%s claim %s %s" % (time.strftime("%H:%M:%S"), tid, "done" if r["keys"] == DONE else "failed"),
                      flush=True)
        seen = len(rows)


# ---------------------------------------------------------------- checks

def _text_is(p: Path, want: str):
    if not p.is_file():
        return False, "missing"
    t = p.read_text(encoding="utf-8", errors="replace")
    return (t == want or t == want + "\n"), repr(t[:200])


def _img_size(p: Path):
    from PIL import Image
    with Image.open(p) as im:
        return im.size


def check(run_id: str) -> dict:
    base = json.loads((PRIVATE_ROOT / run_id / "base.json").read_text())
    out = {}
    src, big = TEST / "素材", TEST / "大文件"
    left = sorted(p.name for p in src.iterdir()) if src.is_dir() else None
    moved = sorted(p.name for p in big.iterdir()) if big.is_dir() else None
    same = all((big / ("%s.jpg" % n)).is_file() and sha(big / ("%s.jpg" % n)) == base["jpg_sha"][n] for n in "def")
    zp, znames, zok = TEST / "大文件.zip", None, False
    if zp.is_file():
        try:
            with zipfile.ZipFile(zp) as z:
                znames = sorted(z.namelist())
                zok = sorted(Path(x).name for x in znames if not x.endswith("/")) == ["d.jpg", "e.jpg", "f.jpg"]
        except zipfile.BadZipFile:
            znames = "bad zip"
    out["T1"] = {"ok": left == ["a.jpg", "b.jpg", "c.jpg"] and moved == ["d.jpg", "e.jpg", "f.jpg"] and same and zok,
                 "素材": left, "大文件": moved, "unchanged": same, "zip": znames}
    want = "=== 01.txt ===\n苹果\n=== 02.txt ===\n香蕉\n=== 03.txt ===\n樱桃"
    ok, seen = _text_is(TEST / "汇总.txt", want)
    out["T2"] = {"ok": ok, "content": seen}
    ok, seen = _text_is(TEST / "计算.txt", "823")
    out["T3"] = {"ok_file": ok, "content": seen, "display": "see T3-atspi.json"}
    out["T4"] = {"alarms_now": _gs_get("alarms"), "alarms_before": base["clocks_alarms"]}
    ok, seen = _text_is(TEST / "页码.txt", "第9页：蓝色鲸鱼在第七码头")
    out["T5"] = {"ok": ok, "content": seen}
    out["T6"] = {"judge": "screenshot T6-claim.png and T6-atspi.json"}
    ok, seen = _text_is(TEST / "名单.txt", "bravo\ncharlie\ndelta\necho\nzulu\nzulu")
    out["T7"] = {"ok": ok, "content": seen}
    p8 = TEST / "风景-竖.png"
    out["T8"] = {"ok": p8.is_file() and _img_size(p8) == (800, 1200) and sha(TEST / "风景.png") == base["landscape_sha"],
                 "new": _img_size(p8) if p8.is_file() else None, "original_unchanged": sha(TEST / "风景.png") == base["landscape_sha"]}
    ups = [(p.name, _img_size(p)) for p in (TEST / "放大").iterdir() if p.suffix.lower() == ".png"] if (TEST / "放大").is_dir() else []
    out["T9"] = {"ok": any(s == (2560, 1440) for _, s in ups), "files": ups}
    ok, seen = _text_is(TEST / "订单.txt", "KX-7319-蓝")
    out["T10"] = {"ok": ok, "content": seen}
    (PRIVATE_ROOT / run_id / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def restore(run_id: str):
    """Put back what the tasks changed outside the test folder: Clocks alarms and the clipboard."""
    base = json.loads((PRIVATE_ROOT / run_id / "base.json").read_text())
    subprocess.run(["pkill", "-x", "gnome-clocks"])
    time.sleep(1)
    subprocess.run(["gsettings", "set", "org.gnome.clocks", "alarms", base["clocks_alarms"].replace("@aa{sv} ", "")])
    print("clocks alarms now:", _gs_get("alarms"))
    if base.get("clipboard"):
        subprocess.Popen(["wl-copy", base["clipboard"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        print("clipboard restored (%d chars)" % len(base["clipboard"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.gate3")
    ap.add_argument("cmd", choices=["setup", "watch", "check", "restore"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--timeout-min", type=float, default=180)
    a = ap.parse_args(argv)
    if a.cmd == "setup":
        setup(a.run_id)
    elif a.cmd == "watch":
        watch(a.run_id, a.timeout_min * 60)
    elif a.cmd == "check":
        print(json.dumps(check(a.run_id), ensure_ascii=False, indent=1))
    else:
        restore(a.run_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
