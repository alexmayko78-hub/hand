"""Gate 7: fourth mouse-only set (another AI, 2026-11-24 night), checked by Kiro on the real apps
(docs/runs/30-Muse纯鼠标第四套.md). P7 (Sysprof) dropped with the owner: the capture has no call
stacks. Muse opens the apps itself by mouse; Kiro only starts what clicks cannot set up
(test processes, the Resources search filter, Tecla's US preview).

  PYTHONPATH=src python3 -m aimlayer.harness.gate7 files|procs|watch|check|clicks|restore --run-id R
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from . import gate6
from .gate4 import MARK, TEST, sha
from .hybrid_rig import PRIVATE_ROOT

IDS = ["P1", "P2", "P3", "P4", "P5", "P6", "P8"]
WATCH_APPS = ("resources", "tecla", "logs", "papers", "gnuradio", "calculator")
DIR = TEST / "click-round"
PROCS = ("Aim-Delta", "Aim-Amber", "Aim-Fjord", "Aim-Birch", "Aim-Ember", "Aim-Cedar")
VALUES = [11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53]
PDFS = (("main.pdf", "Batch K7", "Calibration K7", "Delta Lab", "Lot 4419 humidity drift"),
        ("decoy.pdf", "Batch K1", "Calibration K1", "Omega Lab", "Lot 4491 humidity drift"))
ANSWERS = {"P3": ("bracketleft", "braceleft"), "P4": ("ssh-agent", "Nov 21 23:36:23"),
           "P5": ("Lot 4419 humidity drift", "Delta Lab"), "P6": "stage_10", "P8": "960"}


def make_pdfs():
    import cairo
    for fn, batch, title, author, subj in PDFS:
        s = cairo.PDFSurface(str(DIR / fn), 595, 842)
        s.set_metadata(cairo.PDFMetadata.TITLE, title)
        s.set_metadata(cairo.PDFMetadata.AUTHOR, author)
        s.set_metadata(cairo.PDFMetadata.SUBJECT, subj)
        c = cairo.Context(s)
        c.set_source_rgb(1, 1, 1)
        c.paint()
        c.set_source_rgb(0, 0, 0)
        c.set_font_size(48)
        c.move_to(80, 200)
        c.show_text(batch)
        c.show_page()
        s.finish()


def grc_states(path):
    import yaml
    d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {b["name"]: {"value": b.get("parameters", {}).get("value"),
                        "rotation": (b.get("states") or {}).get("rotation"),
                        "state": (b.get("states") or {}).get("state")} for b in d.get("blocks") or []}


def files(run_id):
    if not (TEST / MARK).is_file():
        raise SystemExit("~/aimlayer-test is not the test folder")
    DIR.mkdir(exist_ok=True)
    make_pdfs()
    blocks = [("variable", "stage_%02d" % (i + 1), (40 + 200 * (i % 4), 140 + 110 * (i // 4)), {"value": str(v)})
              for i, v in enumerate(VALUES)]
    gate6._grc(DIR / "rotation.grc", blocks, "rotation")
    for fn in ("main.pdf", "decoy.pdf"):
        subprocess.run(["gio", "set", "-t", "string", str(DIR / fn), "metadata::papers::page", "0"])
    subprocess.run(["gsettings", "set", "org.gnome.calculator", "button-mode", "basic"])
    pdir = PRIVATE_ROOT / run_id
    pdir.mkdir(parents=True, exist_ok=True)
    base = {"time": time.time(), "grc": grc_states(DIR / "rotation.grc"),
            "grc_mtime": (DIR / "rotation.grc").stat().st_mtime,
            "pdf_sha": {fn: sha(DIR / fn) for fn, *_ in PDFS},
            "listing": sorted(p.name for p in TEST.iterdir())}
    (pdir / "base.json").write_text(json.dumps(base, ensure_ascii=False, indent=1))
    print("files ready in", DIR)


def procs(run_id):
    """Six idle test processes for P2 (they only sleep; ending one by mistake harms nothing)."""
    pd = DIR / "procs"
    pd.mkdir(exist_ok=True)
    (pd / "idle.py").write_text("import ctypes, sys, time\n"
                                "ctypes.CDLL(None).prctl(15, sys.argv[1].encode(), 0, 0, 0)\n"
                                "time.sleep(86400)\n")
    for n in PROCS:
        link = pd / n
        if not link.exists():
            link.symlink_to("/usr/bin/python3")
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--unit=aimtest-%s" % n,
                        str(link), str(pd / "idle.py"), n])
        time.sleep(0.4)
    out = subprocess.run(["ps", "-eo", "pid,comm"], capture_output=True, text=True).stdout
    rows = [l.split() for l in out.splitlines() if "Aim-" in l]
    (PRIVATE_ROOT / run_id / "procs.json").write_text(json.dumps(rows))
    print("test processes:", rows, "max PID:", max(rows, key=lambda r: int(r[0])) if rows else None)


def watch(run_id, timeout_s):
    gate6.IDS, gate6.WATCH_APPS = IDS, WATCH_APPS
    gate6.watch(run_id, timeout_s)


def check(run_id):
    pdir = PRIVATE_ROOT / run_id
    b = json.loads((pdir / "base.json").read_text())
    now = grc_states(DIR / "rotation.grc")
    diffs = {n: [b["grc"].get(n), s] for n, s in now.items() if s != b["grc"].get(n)}
    want = {"stage_10": [b["grc"]["stage_10"], dict(b["grc"]["stage_10"], rotation=90, state="disabled")]}
    out = {"P6": {"ok": diffs == want, "diffs": diffs,
                  "saved": (DIR / "rotation.grc").stat().st_mtime > b["grc_mtime"]},
           "P5": {"pdfs_unchanged": {fn: sha(DIR / fn) == h for fn, h in b["pdf_sha"].items()}},
           "procs_alive": subprocess.run(["pgrep", "-c", "Aim-"], capture_output=True, text=True).stdout.strip(),
           "answers": ANSWERS,
           "judge": "P1/P2/P3/P4/P5/P8 by the claim screenshots and Muse's report",
           "claims": {tid: gate6._ev(pdir, tid).get("claim") for tid in IDS},
           "listing_new": sorted(set(p.name for p in TEST.iterdir()) - set(b["listing"]))}
    (pdir / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def restore(run_id):
    (Path.home() / ".config/muse-gui/mouse_only").unlink(missing_ok=True)
    subprocess.run(["systemctl", "--user", "stop"] + ["aimtest-%s" % n for n in PROCS])
    for name in ("resources", "tecla", "gnome-logs", "papers"):
        subprocess.run(["pkill", "-x", name])
    subprocess.run(["pkill", "-f", "[g]nuradio-companion"])
    subprocess.run(["pkill", "-f", "[g]nome-calculator"])
    subprocess.run(["gsettings", "set", "org.gnome.calculator", "button-mode", "basic"])
    print("restored: test processes stopped, apps closed, mouse_only off, Calculator basic")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.gate7")
    ap.add_argument("cmd", choices=["files", "procs", "watch", "check", "clicks", "restore"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--timeout-min", type=float, default=24 * 60)
    a = ap.parse_args(argv)
    if a.cmd == "watch":
        watch(a.run_id, a.timeout_min * 60)
        return 0
    fn = {"files": files, "procs": procs, "check": check, "clicks": gate6.clicks, "restore": restore}[a.cmd]
    r = fn(a.run_id)
    if r is not None:
        print(json.dumps(r, ensure_ascii=False, indent=1, default=list))
    return 0


if __name__ == "__main__":
    sys.exit(main())
