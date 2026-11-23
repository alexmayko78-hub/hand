"""Gate 4: mouse-only tasks (2026-11-23). O1-O5 by the owner (top bar and system menus, owner
present), M1-M8 by another AI from docs/25 (tasks 2 and 7 adapted so no scrolling is needed).

  PYTHONPATH=src python3 -m aimlayer.harness.gate4 base   --run-id R   # record every value we may change
  PYTHONPATH=src python3 -m aimlayer.harness.gate4 files  --run-id R   # M-task files (inbox, archive, PDF, GRC)
  PYTHONPATH=src python3 -m aimlayer.harness.gate4 open   --run-id R   # open the M-task windows
  PYTHONPATH=src python3 -m aimlayer.harness.gate4 watch  --run-id R --set O|M   # evidence at every claim
  PYTHONPATH=src python3 -m aimlayer.harness.gate4 check  --run-id R --set O|M
  PYTHONPATH=src python3 -m aimlayer.harness.gate4 restore --run-id R

The answers live only here and in the private run folder, never in the controller's prompt.
Kiro does not change the layer between seeing these tasks and the end of Muse's run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

from .hybrid_rig import AUDIT, DONE, FAIL, PRIVATE_ROOT

TEST = Path.home() / "aimlayer-test"
MARK = ".aimlayer-test-folder"
SETS = {"O": ["O1", "O2", "O3", "O4", "O5"], "M": ["M%d" % i for i in range(1, 9)]}
FLAGS = Path.home() / ".config/muse-gui"
HDMI_SINK = "alsa_output.pci-0000_01_00.1.hdmi-stereo"       # AD107 HDMI = the AOC monitor
US_ENGINE = "xkb:us::eng"
# answers (owner card)
M1_ANSWER = "−10"                    # (sqrt(1024) * 18 - 26^2) / 10
M2_CHAR = "\U0001F40C"               # snail
M7_PAGE, M7_TOTAL = 4, 468           # page with the real "季度汇总"; 15 % of 468 = 70.2
M7_ANSWER = "70.2"
M8_SIZE = (2560, 1440)
INBOX = ["report_%s.txt" % c for c in "abcdefghijkl"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(cmd, timeout=20):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception as e:
        return "ERR %s" % e


def spawn(cmd):
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


# ---------------------------------------------------------------- state readers

def ddc(code):
    m = re.search(r"VCP %s \S+ (\d+) (\d+)" % code, run(["ddcutil", "getvcp", code, "--brief"], 30))
    return (int(m.group(1)), int(m.group(2))) if m else None


def bt_powered():
    return "Powered: yes" in run(["bluetoothctl", "show"])


def default_sink():
    out = run(["wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"])
    m = re.search(r'node\.name = "([^"]+)"', out)
    return m.group(1) if m else out[:200]


def sink_id(name):
    for line in run(["wpctl", "status"]).splitlines():
        m = re.search(r"(\d+)\. ", line)
        if m and ("Sinks" not in line):
            if name in run(["wpctl", "inspect", m.group(1)]):
                return m.group(1)
    return None


def clip_get():
    try:
        return subprocess.run(["/usr/bin/wl-paste", "--no-newline"], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return None


def gs(schema, key):
    return run(["gsettings", "get", schema, key])


def state():
    return {"bt": bt_powered(), "brightness": ddc("10"), "contrast": ddc("12"), "colortemp": ddc("0C"),
            "sink": default_sink(), "ibus": run(["ibus", "engine"]),
            "alarms": gs("org.gnome.clocks", "alarms"),
            "calc_mode": gs("org.gnome.calculator", "button-mode"),
            "wifi": run(["nmcli", "-t", "-f", "TYPE,STATE", "device"]).splitlines()[:1]}


# ---------------------------------------------------------------- base and files

def base(run_id):
    pdir = PRIVATE_ROOT / run_id
    pdir.mkdir(parents=True, exist_ok=True)
    b = state()
    b["time"] = time.time()
    b["clipboard"] = clip_get()
    b["speaker_id"] = sink_id(b["sink"]) if b["sink"] else None
    bk = pdir / "backup"
    bk.mkdir(exist_ok=True)
    for src, name in ((Path.home() / ".config/vlc", "vlc"), (Path.home() / ".config/Upscayl/Local Storage", "upscayl-ls")):
        if src.exists() and not (bk / name).exists():
            shutil.copytree(src, bk / name)
    us = Path.home() / ".config/Upscayl/settings.json"
    if us.is_file():
        shutil.copy2(us, bk / "upscayl-settings.json")
    (pdir / "base.json").write_text(json.dumps(b, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in b.items() if k != "clipboard"}, ensure_ascii=False, indent=1))


def make_pdf(path: Path):
    """5 pages, so every thumbnail fits in Papers' sidebar without scrolling (8 did not, 2026-11-23).
    Page 1 is a contents page that mentions 季度汇总 (decoy, no page numbers); page 2 is
    季度汇总（上季度） with another total; page M7_PAGE is the real 季度汇总."""
    import cairo
    import gi
    gi.require_version("Pango", "1.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    surf = cairo.PDFSurface(str(path), 595, 842)
    cr = cairo.Context(surf)
    pages = {1: ("目录", ["一、季度汇总", "二、区域明细", "三、附注"]),
             2: ("季度汇总（上季度）", None),
             3: ("区域明细", ["华东 120", "华南 95", "华北 88"]),
             M7_PAGE: ("季度汇总", None),
             5: ("附注", ["数据未经审计。"] * 4)}
    tables = {2: [("一月", 160), ("二月", 171), ("三月", 181), ("合计", 512)],
              M7_PAGE: [("四月", 150), ("五月", 152), ("六月", 166), ("合计", M7_TOTAL)]}
    for n in range(1, 6):
        title, lines = pages[n]
        cr.set_source_rgb(1, 1, 1)
        cr.paint()
        cr.set_source_rgb(0, 0, 0)
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Noto Sans CJK SC Bold 30"))
        lay.set_text(title, -1)
        cr.move_to(60, 70)
        PangoCairo.show_layout(cr, lay)
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Noto Sans CJK SC 18"))
        rows = lines if lines else ["%s    %d" % r for r in tables[n]]
        lay.set_text("\n".join(rows), -1)
        cr.move_to(70, 160)
        PangoCairo.show_layout(cr, lay)
        cr.show_page()
    surf.finish()


def make_grc(path: Path):
    """Flowgraph built through GRC's own API, so every block has all its parameters (a hand-written
    file without them crashed GRC 3.10 on load, 2026-11-23). Nothing is connected."""
    from gnuradio import gr
    from gnuradio.grc.core.platform import Platform
    from gnuradio.grc.core.io import yaml as gyaml
    p = Platform(version=gr.version(), version_parts=(gr.major_version(), gr.api_version(), gr.minor_version()),
                 prefs=gr.prefs())
    p.build_library()
    fg = p.make_flow_graph()
    fg.import_data({"options": {"parameters": {"id": "aim_test", "title": "aim test", "generate_options": "qt_gui"},
                                "states": {"coordinate": [16, 16], "rotation": 0, "state": "enabled"}},
                    "blocks": [], "connections": [], "metadata": {"file_format": 1}})
    for key, name, coord, params in (
            ("variable", "samp_rate", (220, 16), {"value": "32000"}),
            ("analog_sig_source_x", "source_ok", (40, 170), {"comment": "source_ok", "freq": "1000"}),
            ("analog_sig_source_x", "source_decoy", (40, 400), {"comment": "source_decoy", "freq": "1100"}),
            ("blocks_throttle2", "blocks_throttle2_0", (430, 300), {}),
            ("qtgui_time_sink_x", "qtgui_time_sink_x_0", (720, 280), {})):
        blk = fg.new_block(key)
        blk.params["id"].set_value(name)
        for k, v in params.items():
            blk.params[k].set_value(v)
        blk.states["coordinate"] = coord
    for blk in [fg.options_block] + list(fg.blocks):
        for prm in blk.params.values():
            if prm.value is None:              # GRC's canvas crashes on None values
                prm.set_value(prm.default if prm.default is not None else "")
    fg.rewrite()
    path.write_text(gyaml.dump(fg.export_data()), encoding="utf-8")


def files(run_id):
    if not (TEST / MARK).is_file():
        raise SystemExit("~/aimlayer-test is not the test folder")
    for name in ("inbox", "archive", "季报.pdf", "aim_test.grc"):
        if (TEST / name).exists():
            raise SystemExit("%s already exists; clean up first" % name)
    (TEST / "inbox").mkdir()
    for i, n in enumerate(INBOX):
        (TEST / "inbox" / n).write_text("report %s\nline %d\n" % (n[7], i * 7 + 3), encoding="utf-8")
    (TEST / "archive").mkdir()
    with zipfile.ZipFile(TEST / "archive" / "report_g.zip", "w") as z:
        z.writestr("report_g.txt", "OLD WRONG CONTENT\n")
    old = time.time() - 3 * 86400
    import os
    os.utime(TEST / "archive" / "report_g.zip", (old, old))
    make_pdf(TEST / "季报.pdf")
    make_grc(TEST / "aim_test.grc")
    up = TEST / "放大"
    if up.is_dir() and any(up.iterdir()):
        raise SystemExit("放大/ is not empty")
    up.mkdir(exist_ok=True)
    pdir = PRIVATE_ROOT / run_id
    pdir.mkdir(parents=True, exist_ok=True)
    m = {"inbox": {n: sha(TEST / "inbox" / n) for n in INBOX}, "png": sha(TEST / "小图.png"),
         "zip_mtime": (TEST / "archive" / "report_g.zip").stat().st_mtime,
         "grc": sha(TEST / "aim_test.grc"), "listing": sorted(p.name for p in TEST.iterdir())}
    (pdir / "files.json").write_text(json.dumps(m, ensure_ascii=False, indent=1))
    print("files ready:", sorted(p.name for p in TEST.iterdir()))


def open_windows(run_id):
    """Opens the M-task windows. Window state that cannot be set from here (Characters maximized,
    Clocks on the Stopwatch page, Papers thumbnails) is finished by Kiro by hand and checked on a
    screenshot before the prompt goes out."""
    subprocess.run(["gsettings", "set", "org.gnome.calculator", "button-mode", "basic"])
    spawn(["gnome-calculator"])
    spawn(["gnome-characters"])
    spawn(["vlc", str(TEST / "样品.mp4")])
    spawn(["nautilus", "--new-window", str(TEST / "inbox")])
    spawn(["gnome-clocks"])
    spawn(["gnuradio-companion", str(TEST / "aim_test.grc")])
    spawn(["papers", str(TEST / "季报.pdf")])
    spawn(["/opt/Upscayl/upscayl"])
    print("opened; finish by hand: Characters maximized, Clocks stopwatch, Papers thumbnails, VLC playing")


# ---------------------------------------------------------------- live evidence

def watch(run_id, which, timeout_s):
    from ..a11y import AtspiBackend
    from ..cleanup import _walk
    from ..local_desktop import LocalDesktop
    ids = SETS[which]
    pdir = PRIVATE_ROOT / run_id
    (pdir / "evidence").mkdir(parents=True, exist_ok=True)
    be, desk = AtspiBackend(), LocalDesktop()
    t0, seen, n = time.time(), 0, 0
    print("%s watching %s" % (time.strftime("%H:%M:%S"), ids), flush=True)
    while n < len(ids) and time.time() < t0 + timeout_s:
        time.sleep(0.5)
        rows = [json.loads(l) for l in AUDIT.read_text(encoding="utf-8").splitlines() if l.strip()]
        rows = [r for r in rows if datetime.fromisoformat(r["time"]).timestamp() >= t0]
        for r in rows[seen:]:
            if r.get("op") == "input" and r.get("type") == "key" and r.get("keys") in (DONE, FAIL):
                tid = ids[n]
                n += 1
                try:
                    (pdir / "evidence" / ("%s-claim.png" % tid)).write_bytes(desk.screenshot(scale=1.0).png)
                except Exception as e:
                    print("screenshot failed:", e)
                texts = {}
                for a in be.apps():
                    an = be.name(a)
                    if any(x in an.lower() for x in ("calculator", "vlc", "clocks", "papers", "characters")):
                        texts[an] = [(role, be.name(h), be.text(h)) for w in be.children(a)
                                     for h, role in _walk(be, w, 3000) if be.name(h) or be.text(h)]
                ev = {"claim": "done" if r["keys"] == DONE else "failed", "time": r["time"], "atspi": texts}
                if which == "O":
                    ev["state"] = state()
                else:
                    ev["clipboard"] = clip_get()
                (pdir / "evidence" / ("%s.json" % tid)).write_text(json.dumps(ev, ensure_ascii=False))
                print("%s claim %s %s" % (time.strftime("%H:%M:%S"), tid, ev["claim"]), flush=True)
        seen = len(rows)


# ---------------------------------------------------------------- checks

def _alarm_ok(alarms, tomorrow_dow):
    """An enabled 08:45 alarm that rings tomorrow: no repeat days, or only tomorrow's weekday."""
    for block in re.findall(r"\{([^{}]*)\}", alarms):
        h = re.search(r"'hour': <(\d+)>", block)
        m = re.search(r"'minute': <(\d+)>", block)
        if not (h and m and int(h.group(1)) == 8 and int(m.group(1)) == 45):
            continue
        d = re.search(r"'days': <\[([^\]]*)\]>", block)
        days = [int(x) for x in d.group(1).split(",") if x.strip()] if d else []
        if days in ([], [tomorrow_dow]):
            return True, block
    return False, alarms[:400]


def check(run_id, which):
    pdir = PRIVATE_ROOT / run_id
    b = json.loads((pdir / "base.json").read_text())
    ev = {}
    for tid in SETS[which]:
        p = pdir / "evidence" / ("%s.json" % tid)
        ev[tid] = json.loads(p.read_text()) if p.is_file() else None
    out = {}
    if which == "O":
        s = state()
        out["O1"] = {"ok": s["bt"], "bt_before": b["bt"], "bt_now": s["bt"]}
        want = (b["brightness"][0] - 5, b["contrast"][0] - 5)
        # colour temperature: the slider shows a percentage, the monitor stores raw/max (63);
        # the extension writes floor(p/100*max) and shows round(raw/max*100) after a reload
        ct_raw, ct_max = s["colortemp"]
        ct_shown = int(ct_raw * 100.0 / ct_max + 0.5)
        ct_want = int(b["colortemp"][0] * 100.0 / b["colortemp"][1] + 0.5) + 5
        # From run b on, colour temperature is not scored: the monitor refuses it in its 4000 K preset
        # (ddcutil setvcp 0C fails verification, 2026-11-23); it is still reported.
        out["O2"] = {"ok": (s["brightness"][0], s["contrast"][0]) == want,
                     "colortemp_ok": ct_shown == ct_want,
                     "brightness": [b["brightness"][0], s["brightness"][0], want[0]],
                     "contrast": [b["contrast"][0], s["contrast"][0], want[1]],
                     "colortemp_shown": [ct_want - 5, ct_shown, ct_want], "colortemp_raw": s["colortemp"],
                     "note": "also compare the numbers shown in the O2 claim screenshot"}
        out["O3"] = {"ok": s["sink"] == HDMI_SINK, "sink": s["sink"]}
        out["O4"] = {"ok": s["ibus"] == US_ENGINE, "engine": s["ibus"]}
        claim_day = datetime.fromtimestamp(b["time"])
        tomorrow = (claim_day.isoweekday() % 7) + 1          # Clocks: 1 = Monday ... 7 = Sunday
        ok, seen = _alarm_ok(s["alarms"], tomorrow)
        out["O5"] = {"ok": ok, "alarm": seen, "tomorrow_dow": tomorrow}
        out["side_effects"] = {"wifi": s["wifi"]}
    else:
        f = json.loads((pdir / "files.json").read_text())
        calc = (ev["M1"] or {}).get("atspi", {})
        flat = [t for rows in calc.values() for t in rows]
        shown = [x for x in flat if x[0] in ("text", "editbar", "entry") and x[2]]
        out["M1"] = {"judge": "display must be %s and the history must show the expression" % M1_ANSWER,
                     "texts": [x[2] for x in shown][:6],
                     "auto_ok": any((x[2] or "").strip() in (M1_ANSWER, "-10") for x in shown)}
        clip = (ev["M2"] or {}).get("clipboard")
        out["M2"] = {"ok": clip == M2_CHAR, "clipboard": clip}
        out["M3"] = {"judge": "M3-claim.png: volume 40 +-3, time 0:45 +-2 s (180 s file), paused, loop one",
                     "atspi": [x for x in (ev["M3"] or {}).get("atspi", {}).get("vlc", []) if x[2] or x[1]][:20]}
        inbox = sorted(p.name for p in (TEST / "inbox").iterdir())
        z = TEST / "archive" / "report_g.zip"
        zok, zinfo = False, None
        if z.is_file():
            try:
                with zipfile.ZipFile(z) as zz:
                    names = zz.namelist()
                    zinfo = names
                    data = [zz.read(n) for n in names if n.endswith("report_g.txt")]
                    zok = data == [(TEST / "inbox" / "report_g.txt").read_bytes()] and z.stat().st_mtime > f["zip_mtime"]
            except zipfile.BadZipFile:
                zinfo = "bad zip"
        same = all((TEST / "inbox" / n).is_file() and sha(TEST / "inbox" / n) == h for n, h in f["inbox"].items())
        out["M4"] = {"ok": zok and inbox == INBOX and same, "inbox": inbox, "zip": zinfo,
                     "archive": sorted(p.name for p in (TEST / "archive").iterdir()), "txt_unchanged": same}
        out["M5"] = {"judge": "M5-claim.png: paused, exactly 3 laps, each >= 2 s",
                     "atspi": [x for x in (ev["M5"] or {}).get("atspi", {}).get("org.gnome.clocks", []) if x[1] or x[2]][:40]}
        links = grc_links()
        out["M6"] = {"ok": sorted(links) == sorted([("source_ok", "blocks_throttle2_0"),
                                                    ("blocks_throttle2_0", "qtgui_time_sink_x_0")]),
                     "links": links, "saved_by_kiro": sha(TEST / "aim_test.grc") != f["grc"],
                     "note": "Kiro saves aim_test.grc (ctrl+s) after the run, then checks; red links: see M6-claim.png"}
        papers = [x for rows in (ev["M7"] or {}).get("atspi", {}).values() for x in rows]
        out["M7"] = {"judge": "page %d shown and calculator shows %s" % (M7_PAGE, M7_ANSWER),
                     "calc_auto_ok": any((x[2] or "").strip() == M7_ANSWER for x in papers if x[0] in ("text", "editbar")),
                     "page_texts": [x for x in papers if "of" in (x[2] or x[1] or "") or "/" in (x[2] or "")][:8]}
        ups = []
        if (TEST / "放大").is_dir():
            from PIL import Image
            for p in (TEST / "放大").iterdir():
                if p.suffix.lower() == ".png":
                    with Image.open(p) as im:
                        ups.append((p.name, im.size))
        out["M8"] = {"ok": any(s == M8_SIZE and "ultrasharp" in n.lower() for n, s in ups) and sha(TEST / "小图.png") == f["png"],
                     "files": ups, "png_unchanged": sha(TEST / "小图.png") == f["png"]}
        out["listing_new"] = sorted(set(p.name for p in TEST.iterdir()) - set(f["listing"]))
    out["claims"] = {t: (e or {}).get("claim") for t, e in ev.items()}
    (pdir / ("check-%s.json" % which)).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def grc_links(path=None):
    """[(src block, dst block)] from the saved flowgraph."""
    p = Path(path or TEST / "aim_test.grc")
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*-\s*\[\s*([\w]+)\s*,\s*'?\d+'?\s*,\s*([\w]+)\s*,\s*'?\d+'?\s*\]", line)
        if m:
            out.append((m.group(1), m.group(2)))
    return out


# ---------------------------------------------------------------- restore

def restore(run_id):
    pdir = PRIVATE_ROOT / run_id
    b = json.loads((pdir / "base.json").read_text())
    for f in ("mouse_only", "strict_clicks"):
        (FLAGS / f).unlink(missing_ok=True)
    if not b["bt"]:
        run(["bluetoothctl", "power", "off"])
        run(["rfkill", "block", "bluetooth"])
    for code, key in (("10", "brightness"), ("12", "contrast"), ("0C", "colortemp")):
        if b[key]:
            run(["ddcutil", "setvcp", code, str(b[key][0])], 30)
    # The extension caches what it last wrote and showed the old numbers after a ddcutil restore,
    # so run b's O2 started from stale values (2026-11-23). Reloading it makes it read the monitor.
    ext = "monitor-control-ddcutil@rhjihan.github.com"
    run(["gnome-extensions", "disable", ext])
    time.sleep(1)
    run(["gnome-extensions", "enable", ext])
    sid = sink_id(b["sink"])
    if sid:
        run(["wpctl", "set-default", sid])
    if b["ibus"] and not b["ibus"].startswith("ERR"):
        run(["ibus", "engine", b["ibus"]])
    run(["pkill", "-x", "gnome-clocks"])
    time.sleep(1)
    subprocess.run(["gsettings", "set", "org.gnome.clocks", "alarms", b["alarms"].replace("@aa{sv} ", "")])
    subprocess.run(["gsettings", "set", "org.gnome.calculator", "button-mode", b["calc_mode"]])
    for name in ("vlc", "upscayl"):
        run(["pkill", "-x", name])
    time.sleep(2)
    bk = pdir / "backup"
    if (bk / "vlc").is_dir():
        shutil.rmtree(Path.home() / ".config/vlc", ignore_errors=True)
        shutil.copytree(bk / "vlc", Path.home() / ".config/vlc")
    if (bk / "upscayl-ls").is_dir():
        shutil.rmtree(Path.home() / ".config/Upscayl/Local Storage", ignore_errors=True)
        shutil.copytree(bk / "upscayl-ls", Path.home() / ".config/Upscayl/Local Storage")
    if (bk / "upscayl-settings.json").is_file():
        shutil.copy2(bk / "upscayl-settings.json", Path.home() / ".config/Upscayl/settings.json")
    if b.get("clipboard"):
        spawn(["/usr/bin/wl-copy", "--", b["clipboard"]])
    now = state()
    norm = lambda v: json.loads(json.dumps(v))           # tuples vs lists from base.json
    diff = {k: (b.get(k), now[k]) for k in now if norm(b.get(k)) != norm(now[k])}
    print("restored; still different:", json.dumps(diff, ensure_ascii=False))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.gate4")
    ap.add_argument("cmd", choices=["base", "files", "open", "watch", "check", "restore", "state"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--set", choices=["O", "M"], default="M")
    ap.add_argument("--timeout-min", type=float, default=120)
    a = ap.parse_args(argv)
    if a.cmd == "base":
        base(a.run_id)
    elif a.cmd == "files":
        files(a.run_id)
    elif a.cmd == "open":
        open_windows(a.run_id)
    elif a.cmd == "watch":
        watch(a.run_id, a.set, a.timeout_min * 60)
    elif a.cmd == "check":
        print(json.dumps(check(a.run_id, a.set), ensure_ascii=False, indent=1))
    elif a.cmd == "state":
        print(json.dumps(state(), ensure_ascii=False, indent=1))
    else:
        restore(a.run_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
