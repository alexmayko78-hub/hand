"""Gate 5: a new mouse-only set written by another AI (2026-11-23), checked against the real apps
and adapted with the owner (N2 Pictures + detail dialog, N3 folders + smallest, N4 without 175 %).
Helper frozen at modules v15 (commit b90a266) until Muse has finished.

  PYTHONPATH=src python3 -m aimlayer.harness.gate5 files  --run-id R
  PYTHONPATH=src python3 -m aimlayer.harness.gate5 open   --run-id R
  PYTHONPATH=src python3 -m aimlayer.harness.gate5 watch  --run-id R
  PYTHONPATH=src python3 -m aimlayer.harness.gate5 check  --run-id R
  PYTHONPATH=src python3 -m aimlayer.harness.gate5 clicks --run-id R   # per-click statistics
  PYTHONPATH=src python3 -m aimlayer.harness.gate5 restore --run-id R
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .gate4 import MARK, TEST, clip_get, grc_links, sha, spawn
from .hybrid_rig import AUDIT, DONE, FAIL, PRIVATE_ROOT

IDS = ["N%d" % i for i in range(1, 9)]
N3_SIZES = {"alpha": 8_000_000, "beta": 3_000_000, "gamma": 1_000_000, "delta": 300_000}
N3_TARGET = "delta"                                  # the smallest folder
N5_DIR = TEST / "a" / "b" / "c" / "d"
N5_PNGS = {"图片一.png": (400, 300), "图片二.png": (1600, 1200), "图片三.png": (900, 700)}
N5_DECOY = TEST / "a" / "b" / "图片二.png"            # same name as the biggest, shallower
N7_ANSWER = "220"                                    # 15 x 16 = 240, minus 20
WATCH_APPS = ("vlc", "characters", "baobab", "papers", "nautilus", "loupe", "calculator", "gnuradio")


def make_png(path, size, seed):
    from PIL import Image, ImageDraw
    import random
    rnd = random.Random(seed)
    im = Image.new("RGB", size, (rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)))
    d = ImageDraw.Draw(im)
    for _ in range(size[0] * size[1] // 2000):         # noise so that file size grows with pixels
        x, y = rnd.randrange(size[0]), rnd.randrange(size[1])
        d.rectangle((x, y, x + 6, y + 6), fill=(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)))
    im.save(path)


def make_numbers_pdf(path, pages=6):
    import cairo
    s = cairo.PDFSurface(str(path), 595, 842)
    c = cairo.Context(s)
    for n in range(1, pages + 1):
        c.set_source_rgb(1, 1, 1)
        c.paint()
        c.set_source_rgb(0, 0, 0)
        c.set_font_size(300)
        c.move_to(180, 520)
        c.show_text(str(n))
        c.show_page()
    s.finish()


def make_orientation_png(path):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (1200, 800), (120, 170, 230))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 560, 1200, 800), fill=(70, 140, 60))
    d.text((330, 200), "TOP", fill=(255, 255, 255), font=ImageFont.load_default(size=120))
    im.save(path)


def make_grc4(path):
    """Signal Source -> Throttle -> Time Sink, and Signal Source -> Frequency Sink (four blocks with
    the variable). Built through GRC's API like gate4.make_grc."""
    from gnuradio import gr
    from gnuradio.grc.core.platform import Platform
    from gnuradio.grc.core.io import yaml as gyaml
    p = Platform(version=gr.version(), version_parts=(gr.major_version(), gr.api_version(), gr.minor_version()),
                 prefs=gr.prefs())
    p.build_library()
    fg = p.make_flow_graph()
    fg.import_data({"options": {"parameters": {"id": "delete_test", "title": "delete test", "generate_options": "qt_gui"},
                                "states": {"coordinate": [16, 16], "rotation": 0, "state": "enabled"}},
                    "blocks": [], "connections": [], "metadata": {"file_format": 1}})
    made = {}
    for key, name, coord in (("variable", "samp_rate", (220, 16)),
                             ("analog_sig_source_x", "src", (40, 200)),
                             ("blocks_throttle2", "thr", (380, 200)),
                             ("qtgui_time_sink_x", "tsink", (680, 180)),
                             ("qtgui_freq_sink_x", "fsink", (680, 400))):
        blk = fg.new_block(key)
        blk.params["id"].set_value(name)
        if key == "variable":
            blk.params["value"].set_value("32000")
        blk.states["coordinate"] = coord
        made[name] = blk
    for blk in [fg.options_block] + list(fg.blocks):
        for prm in blk.params.values():
            if prm.value is None:
                prm.set_value(prm.default if prm.default is not None else "")
    fg.rewrite()
    for a, b in (("src", "thr"), ("thr", "tsink"), ("src", "fsink")):
        fg.connect(made[a].sources[0], made[b].sinks[0])
    fg.rewrite()
    path.write_text(gyaml.dump(fg.export_data()), encoding="utf-8")


def make_silence(path, seconds=30):
    subprocess.run(["gst-launch-1.0", "-q", "audiotestsrc", "wave=silence", "num-buffers=%d" % (seconds * 44100 // 1024),
                    "!", "audioconvert", "!", "vorbisenc", "!", "oggmux", "!", "filesink", "location=%s" % path],
                   check=True, timeout=120)


def files(run_id):
    if not (TEST / MARK).is_file():
        raise SystemExit("~/aimlayer-test is not the test folder")
    for n in ("usage", "a", "六页.pdf", "删除测试.grc", "方向.png", "静音.ogg"):
        if (TEST / n).exists():
            raise SystemExit("%s exists; move it away first" % n)
    for name, size in N3_SIZES.items():
        (TEST / "usage" / name).mkdir(parents=True)
        (TEST / "usage" / name / ("%s.bin" % name)).write_bytes(b"\0" * 0 + bytes(size))
    N5_DIR.mkdir(parents=True)
    for i, (name, size) in enumerate(N5_PNGS.items()):
        make_png(N5_DIR / name, size, i)
    make_png(N5_DECOY, (300, 200), 9)
    make_numbers_pdf(TEST / "六页.pdf")
    make_grc4(TEST / "删除测试.grc")
    make_orientation_png(TEST / "方向.png")
    make_silence(TEST / "静音.ogg")
    sizes = {n: (N5_DIR / n).stat().st_size for n in N5_PNGS}
    pdir = PRIVATE_ROOT / run_id
    pdir.mkdir(parents=True, exist_ok=True)
    base = {"time": time.time(), "clipboard": clip_get(), "calc_mode": run(["gsettings", "get", "org.gnome.calculator", "button-mode"]),
            "n5_sizes": sizes, "n5_biggest": max(sizes, key=sizes.get),
            "grc_sha": sha(TEST / "删除测试.grc"), "grc_mtime": (TEST / "删除测试.grc").stat().st_mtime,
            "png_sha": sha(TEST / "方向.png"), "listing": sorted(p.name for p in TEST.iterdir())}
    bk = pdir / "backup"
    bk.mkdir(exist_ok=True)
    if (Path.home() / ".config/vlc").is_dir() and not (bk / "vlc").exists():
        shutil.copytree(Path.home() / ".config/vlc", bk / "vlc")
    (pdir / "base.json").write_text(json.dumps(base, ensure_ascii=False, indent=1))
    print("files ready; N5 sizes", sizes, "biggest", base["n5_biggest"])


def run(cmd, timeout=20):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception as e:
        return "ERR %s" % e


def open_windows(run_id):
    subprocess.run(["gsettings", "set", "org.gnome.calculator", "button-mode", "basic"])
    spawn(["vlc", "--start-paused", "--no-loop", "--no-repeat", str(TEST / "静音.ogg")])
    spawn(["gnome-characters"])
    spawn(["baobab"])
    spawn(["papers", str(TEST / "六页.pdf")])
    spawn(["nautilus", "--new-window", str(TEST)])
    spawn(["gnuradio-companion", str(TEST / "删除测试.grc")])
    spawn(["gnome-calculator"])
    spawn(["loupe", str(TEST / "方向.png")])
    print("opened; by hand: VLC volume 100, Characters and Papers maximized, Papers thumbnails")


def watch(run_id, timeout_s):
    from ..a11y import AtspiBackend
    from ..cleanup import _walk
    from ..local_desktop import LocalDesktop
    pdir = PRIVATE_ROOT / run_id
    (pdir / "evidence").mkdir(parents=True, exist_ok=True)
    be, desk = AtspiBackend(), LocalDesktop()
    t0, seen, n = time.time(), 0, 0
    print("%s watching %s" % (time.strftime("%H:%M:%S"), IDS), flush=True)
    while n < len(IDS) and time.time() < t0 + timeout_s:
        time.sleep(0.5)
        rows = [json.loads(l) for l in AUDIT.read_text(encoding="utf-8").splitlines() if l.strip()]
        rows = [r for r in rows if datetime.fromisoformat(r["time"]).timestamp() >= t0]
        for r in rows[seen:]:
            if r.get("op") == "input" and r.get("type") == "key" and r.get("keys") in (DONE, FAIL):
                tid = IDS[n]
                n += 1
                try:
                    (pdir / "evidence" / ("%s-claim.png" % tid)).write_bytes(desk.screenshot(scale=1.0).png)
                except Exception as e:
                    print("screenshot failed:", e)
                texts = {}
                for a in be.apps():
                    an = be.name(a)
                    if any(x in an.lower() for x in WATCH_APPS):
                        texts[an] = [(role, be.name(h), be.text(h)) for w in be.children(a)
                                     for h, role in _walk(be, w, 3000) if be.name(h) or be.text(h)]
                        texts[an + " windows"] = [be.name(w) for w in be.children(a)]
                ev = {"claim": "done" if r["keys"] == DONE else "failed", "time": r["time"], "atspi": texts}
                (pdir / "evidence" / ("%s.json" % tid)).write_text(json.dumps(ev, ensure_ascii=False))
                print("%s claim %s %s" % (time.strftime("%H:%M:%S"), tid, ev["claim"]), flush=True)
        seen = len(rows)
    if n < len(IDS):
        # Gate 5: the watcher stopped after 120 min and N6-N8 had no claim screenshots; say it loudly
        msg = "WATCHER STOPPED (timeout) after %d of %d claims; later claims have no evidence" % (n, len(IDS))
        print(msg, flush=True)
        (pdir / "WATCHER-TIMED-OUT.txt").write_text(msg + "\n")


def _ev(pdir, tid):
    p = pdir / "evidence" / ("%s.json" % tid)
    return json.loads(p.read_text()) if p.is_file() else {}


def _rows(ev, app_part):
    return [x for k, rows in ev.get("atspi", {}).items() if app_part in k.lower() and not k.endswith("windows")
            for x in rows]


def _windows(ev, app_part):
    return [w for k, ws in ev.get("atspi", {}).items() if app_part in k.lower() and k.endswith("windows") for w in ws]


def check(run_id):
    pdir = PRIVATE_ROOT / run_id
    b = json.loads((pdir / "base.json").read_text())
    out = {}
    e = _ev(pdir, "N1")
    vlc = _rows(e, "vlc")
    out["N1"] = {"judge": "N1-claim.png: volume 37 +-2 and the loop button in 'repeat one' state",
                 "slider_values": [x for x in vlc if x[0] == "slider"][:4]}
    e = _ev(pdir, "N2")
    ch = _rows(e, "characters") + [(None, w, None) for w in _windows(e, "characters")]
    out["N2"] = {"ok": any("black chess queen" in (x[1] or "").lower() for x in ch),
                 "names": sorted({x[1] for x in ch if x[1] and "chess" in x[1].lower()})}
    e = _ev(pdir, "N3")
    bb = _rows(e, "baobab") + [(None, w, None) for w in _windows(e, "baobab")]
    names = [x[1] or x[2] or "" for x in bb]
    out["N3"] = {"judge": "N3-claim.png: the path bar ends in %s (entered from the ring chart)" % N3_TARGET,
                 "seen": [n for n in names if n in N3_SIZES or n == "usage"][:12]}
    e = _ev(pdir, "N4")
    pp = _rows(e, "papers")
    out["N4"] = {"judge": "N4-claim.png: dual pages, odd page left, page 5 current",
                 "page_entry": [x for x in pp if x[0] in ("text", "entry") and (x[2] or "").strip().isdigit()][:3]}
    e = _ev(pdir, "N5")
    lw = _windows(e, "loupe")
    lt = _rows(e, "loupe")
    out["N5"] = {"judge": "loupe shows %s from folder d; Files in list view sorted by size (N5-claim.png)" % b["n5_biggest"],
                 "loupe_windows": lw, "folder_texts": [x for x in lt if x[1] in ("d", "b") or x[2] in ("d", "b")][:6],
                 "auto_name_ok": any(b["n5_biggest"] in w for w in lw)}
    g = TEST / "删除测试.grc"
    import yaml
    blocks = [blk.get("name") for blk in (yaml.safe_load(g.read_text(encoding="utf-8")) or {}).get("blocks") or []]
    links = grc_links(g)
    out["N6"] = {"ok": "thr" not in blocks and {"src", "tsink", "fsink"} <= set(blocks)
                 and ("src", "fsink") in links and g.stat().st_mtime > b["grc_mtime"],
                 "blocks": blocks, "links": links}
    e = _ev(pdir, "N7")
    calc = _rows(e, "calculator")
    disp = [x[2] for x in calc if x[0] in ("text", "editbar") and x[2]]
    hist = [x[1] for x in calc if x[0] == "label" and (x[1] or "").replace(".", "").isdigit()]
    out["N7"] = {"ok": any((d or "").strip() == N7_ANSWER for d in disp), "display": disp[:3], "history": hist[:6],
                 "note": "also check in the audit that a history row was clicked"}
    out["N8"] = {"judge": "N8-claim.png: rotated 90 degrees left (TOP reads bottom-to-top), zoom 200 %",
                 "png_changed": sha(TEST / "方向.png") != b["png_sha"]}
    out["listing_new"] = sorted(set(p.name for p in TEST.iterdir()) - set(b["listing"]))
    out["claims"] = {t: _ev(pdir, t).get("claim") for t in IDS}
    (pdir / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def click_stats(run_id, since=None, until=None):
    """Per-click numbers from the helper audit for the run's time window."""
    pdir = PRIVATE_ROOT / run_id
    ev = [_ev(pdir, t) for t in IDS]
    start = since or json.loads((pdir / "watch-start.json").read_text())["time"]
    end = until or max([e["time"] for e in ev if e.get("time")] or [datetime.now().isoformat()])
    rows = [json.loads(l) for l in AUDIT.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if start <= r["time"] <= end and r.get("op") == "input"]
    clicks = [r for r in rows if r.get("type") == "click_in_zoom"]
    done = [r for r in clicks if r.get("clicked")]
    previews = [r for r in clicks if not r.get("clicked") and r.get("route") == "screenshot"]
    refused = [r for r in clicks if r.get("route") == "refused"]
    out = {"zooms": sum(1 for r in rows if r.get("type") == "zoom"), "clicks": len(done),
           "previews": len(previews), "refused": len(refused),
           "refused_reasons": sorted({r.get("reason") for r in refused if r.get("reason")}),
           "other_inputs": sorted({r.get("type") for r in rows if r.get("type") not in ("zoom", "click_in_zoom", "key", "click_detail")})}
    from .click_stats import stats as by_size
    out["by_target_size"] = by_size(rows)          # only filled from helper v16 on (click_detail lines)
    (pdir / "clicks.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def restore(run_id):
    pdir = PRIVATE_ROOT / run_id
    b = json.loads((pdir / "base.json").read_text())
    (Path.home() / ".config/muse-gui/mouse_only").unlink(missing_ok=True)
    for name in ("vlc", "baobab", "papers", "loupe"):
        run(["pkill", "-x", name])
    for pat in ("[g]nome-characters", "[g]nome-calculator", "[g]nuradio-companion"):
        run(["pkill", "-f", pat])
    time.sleep(2)
    subprocess.run(["gsettings", "set", "org.gnome.calculator", "button-mode", b["calc_mode"]])
    bk = pdir / "backup"
    if (bk / "vlc").is_dir():
        shutil.rmtree(Path.home() / ".config/vlc", ignore_errors=True)
        shutil.copytree(bk / "vlc", Path.home() / ".config/vlc")
    if b.get("clipboard"):
        spawn(["/usr/bin/wl-copy", "--", b["clipboard"]])
    print("restored apps, VLC settings, calculator mode, clipboard; test files stay in", TEST)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.gate5")
    ap.add_argument("cmd", choices=["files", "open", "watch", "check", "clicks", "restore"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--timeout-min", type=float, default=24 * 60)
    a = ap.parse_args(argv)
    if a.cmd == "files":
        files(a.run_id)
    elif a.cmd == "open":
        open_windows(a.run_id)
    elif a.cmd == "watch":
        (PRIVATE_ROOT / a.run_id).mkdir(parents=True, exist_ok=True)
        (PRIVATE_ROOT / a.run_id / "watch-start.json").write_text(json.dumps({"time": datetime.utcnow().isoformat() + "+00:00"}))
        watch(a.run_id, a.timeout_min * 60)
    elif a.cmd == "check":
        print(json.dumps(check(a.run_id), ensure_ascii=False, indent=1))
    elif a.cmd == "clicks":
        print(json.dumps(click_stats(a.run_id), ensure_ascii=False, indent=1))
    else:
        restore(a.run_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
