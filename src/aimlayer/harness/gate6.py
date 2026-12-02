"""Gate 6: third mouse-only set (another AI, 2026-11-24), checked on the real apps and adapted with
the owner: P1 answer is the glyph count (name and style show in the title bar), P2 moved from Logs
to a local help document (Logs cannot open a file), P5 without bookmarks (Papers has none).
Helper modules v17 (commit 7ea25bf): one mark fix made after the tasks were seen (owner agreed).

  PYTHONPATH=src python3 -m aimlayer.harness.gate6 files|open|watch|check|clicks|restore --run-id R
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

from .gate4 import MARK, TEST, clip_get, sha, spawn
from .hybrid_rig import AUDIT, DONE, FAIL, PRIVATE_ROOT

IDS = ["P%d" % i for i in range(1, 9)]
DIRS = ("font", "help-racks", "help-batches", "sysprof", "pdf", "grc")
FONT_SRC = Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Oblique.ttf")
ANSWERS = {"P1": "2710", "P2": ("AIM-03", "R7K"), "P3": ("Inspection Card 40", "V6P2"),
           "P5": 5, "P6": "B3", "P8": "Repack Bits"}
WATCH_APPS = ("font", "yelp", "sysprof", "papers", "gnuradio")


def run(cmd, timeout=60):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception as e:
        return "ERR %s" % e


# ---------------------------------------------------------------- help documents (Mallard)

def _page(pid, title, body, kind="topic"):
    return ('<page xmlns="http://projectmallard.org/1.0/" type="%s" id="%s">\n<title>%s</title>\n%s\n</page>\n'
            % (kind, pid, title, body))


def _links(rows):
    return "<list>\n" + "\n".join('<item><p><link xref="%s">%s</link>: %d</p></item>' % (x, n, c)
                                  for x, n, c in rows) + "\n</list>"


def make_racks(d: Path):
    d.mkdir(parents=True)
    tree = {"index": ("Inspection Racks", [("rack01", "Rack-01", 8), ("rack02", "Rack-02", 13), ("rack03", "Rack-03", 11)]),
            "rack01": ("Rack-01", [("port21", "Port-21", 4), ("port22", "Port-22", 3)]),
            "rack03": ("Rack-03", [("port31", "Port-31", 5), ("port33", "Port-33", 6)]),
            "rack02": ("Rack-02", [("port17", "Port-17", 6), ("port71", "Port-71", 9), ("port11", "Port-11", 7)]),
            "port17": ("Port-17", [("card17a", "Card-17", 2)]),
            "port11": ("Port-11", [("card11a", "Card-11", 3)]),
            "port21": ("Port-21", [("card21a", "Card-21", 1)]), "port22": ("Port-22", [("card22a", "Card-22", 2)]),
            "port31": ("Port-31", [("card31a", "Card-31", 4)]), "port33": ("Port-33", [("card33a", "Card-33", 1)]),
            "port71": ("Port-71", [("card04", "Card-04", 3), ("card40", "Card-40", 8), ("card44", "Card-44", 5)])}
    for pid, (title, rows) in tree.items():
        body = "<p>Open the entry with the most pending items.</p>\n" + _links(rows)
        (d / ("%s.page" % pid)).write_text(_page(pid, title, body, "guide" if pid == "index" else "topic"))
    codes = {"card04": "Q3L8", "card40": "V6P2", "card44": "M5T1", "card17a": "A1B2", "card11a": "C3D4",
             "card21a": "E5F6", "card22a": "G7H8", "card31a": "J9K1", "card33a": "N2P3"}
    for pid, code in codes.items():
        num = re.sub(r"\D", "", pid)
        title = "Inspection Card %s" % num
        (d / ("%s.page" % pid)).write_text(_page(pid, title, "<p>No further entries.</p>\n<p>Check code: %s</p>" % code))


def make_batches(d: Path):
    d.mkdir(parents=True)
    rows = [("AIM-01", 35, "H2M"), ("AIM-02", 47, "P8D"), ("AIM-03", 52, "R7K"),
            ("AIM-04", 68, "T4N"), ("AIM-05", 83, "W9C"), ("AIM-06", 95, "Y3F")]
    order = [3, 0, 5, 1, 4, 2]                         # not sorted by time
    table = "<table frame=\"all\" rules=\"rows\">\n<tr><td><p>Batch</p></td><td><p>Elapsed (ms)</p></td></tr>\n"
    for i in order:
        b, ms, _ = rows[i]
        table += '<tr><td><p><link xref="%s">%s</link></p></td><td><p>%d</p></td></tr>\n' % (b.lower().replace("-", ""), b, ms)
    table += "</table>"
    (d / "index.page").write_text(_page("index", "Batch Timings", "<p>Each batch has a detail page with its receipt.</p>\n" + table, "guide"))
    for b, ms, rc in rows:
        pid = b.lower().replace("-", "")
        (d / ("%s.page" % pid)).write_text(_page(pid, "Batch %s" % b,
                                                 "<p>Elapsed: %d ms</p>\n<p>Receipt: %s</p>" % (ms, rc)))


# ---------------------------------------------------------------- PDFs

def make_reports(path: Path):
    import cairo
    s = cairo.PDFSurface(str(path), 595, 842)
    c = cairo.Context(s)
    root = s.add_outline(cairo.PDF_OUTLINE_ROOT, "Reports", "page=1", 0)
    mon = s.add_outline(root, "Monthly", "page=1", 0)
    for name, pg in (("Report-A", 3), ("Report-B", 5), ("Report-C", 7)):
        s.add_outline(mon, name, "page=%d" % pg, 0)
    for n in range(1, 9):
        c.set_source_rgb(1, 1, 1)
        c.paint()
        c.set_source_rgb(0, 0, 0)
        c.set_font_size(36)
        if n == 1:
            c.move_to(60, 90)
            c.show_text("Report index")
            c.set_font_size(24)
            for i, line in enumerate(("Report     Done / Total     Page", "Report-A   4 / 5   3",
                                      "Report-B   7 / 8   5", "Report-C   5 / 6   7")):
                c.move_to(60, 170 + 50 * i)
                c.show_text(line)
        else:
            name = {3: "Report-A", 5: "Report-B", 7: "Report-C"}.get(n, "Notes")
            c.move_to(60, 90)
            c.show_text(name)
        c.set_font_size(60)
        c.move_to(480, 800)
        c.show_text(str(n))
        c.show_page()
    s.finish()


def make_notes(path: Path):
    """One page, 12 Text annotations (16x16) on a 3x4 grid, each with a printed A1..C4 label."""
    objs, annots, content = [], [], ["BT /F1 14 Tf"]

    def add(b):
        objs.append(b)
        return len(objs)
    for r, row in enumerate("ABC"):
        for col in range(1, 5):
            x, y = 150 + (col - 1) * 60, 600 - r * 60
            content.append("1 0 0 1 %d %d Tm (%s%d) Tj" % (x - 30, y + 2, row, col))
            annots.append((x, y, "%s%d" % (row, col)))
    content.append("ET")
    stream = "\n".join(content).encode()
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    cont = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    ids = [add(("<< /Type /Annot /Subtype /Text /Rect [%d %d %d %d] /Contents (note %s) /T (aimlayer) "
                "/Name /Note /NM (note-%s) /F 4 >>" % (x, y, x + 16, y + 16, lab, lab)).encode()) for x, y, lab in annots]
    page, pages = add(None), add(None)
    objs[page - 1] = ("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 595 842] /Contents %d 0 R /Resources "
                      "<< /Font << /F1 %d 0 R >> >> /Annots [%s] >>" % (pages, cont, font, " ".join("%d 0 R" % i for i in ids))).encode()
    objs[pages - 1] = ("<< /Type /Pages /Kids [%d 0 R] /Count 1 >>" % page).encode()
    cat = add(("<< /Type /Catalog /Pages %d 0 R >>" % pages).encode())
    out, offs = bytearray(b"%PDF-1.7\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, cat, xref)
    path.write_bytes(bytes(out))


def note_icons(path: Path):
    """{label: icon name} from a PDF written by us or re-saved by Papers (objects may be in
    compressed object streams after a save)."""
    data = path.read_bytes()
    chunks = [data]
    for m in re.finditer(rb"stream\r?\n", data):
        start = m.end()
        end = data.find(b"endstream", start)
        try:
            chunks.append(zlib.decompress(data[start:end]))
        except Exception:
            pass
    out = {}
    for ch in chunks:
        for m in re.finditer(rb"<<(?:[^<>]|<<[^<>]*>>)*?/Subtype\s*/Text(?:[^<>]|<<[^<>]*>>)*?>>", ch):
            d = m.group(0)
            lab = re.search(rb"/NM\s*\(note-([A-C][1-4])\)", d)
            name = re.search(rb"/Name\s*/(\w+)", d)
            if lab:
                out[lab.group(1).decode()] = name.group(1).decode() if name else "Note"
    return out


# ---------------------------------------------------------------- GRC

def _grc(path: Path, blocks, opts_id):
    from gnuradio import gr
    from gnuradio.grc.core.platform import Platform
    from gnuradio.grc.core.io import yaml as gyaml
    p = Platform(version=gr.version(), version_parts=(gr.major_version(), gr.api_version(), gr.minor_version()),
                 prefs=gr.prefs())
    p.build_library()
    fg = p.make_flow_graph()
    fg.import_data({"options": {"parameters": {"id": opts_id, "title": opts_id, "generate_options": "qt_gui"},
                                "states": {"coordinate": [16, 16], "rotation": 0, "state": "enabled"}},
                    "blocks": [], "connections": [], "metadata": {"file_format": 1}})
    for key, name, coord, params in blocks:
        blk = fg.new_block(key)
        blk.params["id"].set_value(name)
        for k, v in params.items():
            blk.params[k].set_value(v)
        blk.states["coordinate"] = coord
    for blk in [fg.options_block] + list(fg.blocks):
        for prm in blk.params.values():
            if prm.value is None:
                prm.set_value(prm.default if prm.default is not None else "")
    fg.rewrite()
    path.write_text(gyaml.dump(fg.export_data()), encoding="utf-8")


def make_sources(path: Path):
    _grc(path, [("variable", "samp_rate", (220, 16), {"value": "32000"})] +
         [("analog_sig_source_x", "analog_sig_source_%d" % i, (40 + 230 * i, 200),
           {"freq": str(f), "type": "complex", "waveform": "analog.GR_COS_WAVE"})
          for i, f in enumerate((900, 1100, 1300))], "sources")


def grc_blocks(path: Path):
    import yaml
    d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {b["name"]: b.get("parameters", {}) for b in d.get("blocks") or []}


# ---------------------------------------------------------------- setup

def files(run_id):
    if not (TEST / MARK).is_file():
        raise SystemExit("~/aimlayer-test is not the test folder")
    for n in DIRS:
        if (TEST / n).exists():
            raise SystemExit("%s exists; move it away first" % n)
    (TEST / "font").mkdir()
    shutil.copyfile(FONT_SRC, TEST / "font" / "sample.ttf")
    make_racks(TEST / "help-racks")
    make_batches(TEST / "help-batches")
    (TEST / "sysprof").mkdir()
    run(["sysprof-cli", "--no-sysprofd", "--no-perf", "--memprof", "--no-debuginfod", "-f",
         str(TEST / "sysprof" / "capture.syscap"), "--", "python3", "-c",
         "import json; x=[json.dumps({'a': i, 'b': list(range(50))}) for i in range(20000)]"], 120)
    (TEST / "pdf").mkdir()
    make_reports(TEST / "pdf" / "reports.pdf")
    make_notes(TEST / "pdf" / "notes.pdf")
    (TEST / "grc").mkdir()
    make_sources(TEST / "grc" / "sources.grc")
    _grc(TEST / "grc" / "library.grc", [("variable", "samp_rate", (220, 16), {"value": "32000"})], "library")
    pdir = PRIVATE_ROOT / run_id
    pdir.mkdir(parents=True, exist_ok=True)
    base = {"time": time.time(), "clipboard": clip_get(),
            "sources": grc_blocks(TEST / "grc" / "sources.grc"),
            "library_sha": sha(TEST / "grc" / "library.grc"),
            "sources_mtime": (TEST / "grc" / "sources.grc").stat().st_mtime,
            "notes_icons": note_icons(TEST / "pdf" / "notes.pdf"),
            "listing": sorted(p.name for p in TEST.iterdir())}
    (pdir / "base.json").write_text(json.dumps(base, ensure_ascii=False, indent=1))
    print("files ready:", DIRS, "capture", (TEST / "sysprof" / "capture.syscap").is_file(),
          "notes", base["notes_icons"])


def open_windows(run_id):
    spawn(["gnome-font-viewer", str(TEST / "font" / "sample.ttf")])
    spawn(["yelp", str(TEST / "help-batches" / "index.page")])
    time.sleep(2)
    spawn(["yelp", str(TEST / "help-racks" / "index.page")])
    spawn(["sysprof", str(TEST / "sysprof" / "capture.syscap")])
    spawn(["papers", str(TEST / "pdf" / "reports.pdf")])
    time.sleep(2)
    spawn(["papers", str(TEST / "pdf" / "notes.pdf")])
    spawn(["gnuradio-companion", str(TEST / "grc" / "sources.grc")])
    time.sleep(3)
    spawn(["gnuradio-companion", str(TEST / "grc" / "library.grc")])
    print("opened; by hand: maximize Fonts, Yelp x2, Sysprof, Papers x2, GRC x2; reports.pdf sidebar closed")


# ---------------------------------------------------------------- evidence and checks

def watch(run_id, timeout_s):
    from ..a11y import AtspiBackend
    from ..cleanup import _walk
    from ..local_desktop import LocalDesktop
    pdir = PRIVATE_ROOT / run_id
    (pdir / "evidence").mkdir(parents=True, exist_ok=True)
    (pdir / "watch-start.json").write_text(json.dumps({"time": datetime.now(timezone.utc).isoformat()}))
    be, desk = AtspiBackend(), LocalDesktop()
    t0, seen = time.time(), 0
    print("%s watching %s" % (time.strftime("%H:%M:%S"), IDS), flush=True)
    done_ids = set()                         # tasks with a claim (Codex review 2026-11-27)
    while len(done_ids) < len(IDS) and time.time() < t0 + timeout_s:
        time.sleep(0.5)
        rows = [json.loads(l) for l in AUDIT.read_text(encoding="utf-8").splitlines() if l.strip()]
        rows = [r for r in rows if datetime.fromisoformat(r["time"]).timestamp() >= t0]
        for r in rows[seen:]:
            marker = r.get("op") == "input" and r.get("type") == "key" and r.get("keys") in (DONE, FAIL)
            claimed = r.get("op") == "input" and r.get("type") == "claim_detail" and r.get("recorded")
            if marker or claimed:                # claim (v25) takes no key, so popovers stay open
                tid = _claim_target(r, claimed, done_ids, pdir)
                if tid in IDS:
                    done_ids.add(tid)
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
                if claimed:
                    ev = {"claim": r.get("status"), "time": r["time"], "atspi": texts,
                          "task": r.get("task"), "evidence": r.get("evidence"), "limitation": r.get("limitation")}
                else:
                    ev = {"claim": "done" if r["keys"] == DONE else "failed", "time": r["time"], "atspi": texts}
                (pdir / "evidence" / ("%s.json" % tid)).write_text(json.dumps(ev, ensure_ascii=False))
                print("%s claim %s %s" % (time.strftime("%H:%M:%S"), tid, ev["claim"]), flush=True)
        seen = len(rows)
    if len(done_ids) < len(IDS):
        msg = "WATCHER STOPPED (timeout) after %d of %d claims" % (len(done_ids), len(IDS))
        print(msg, flush=True)
        (pdir / "WATCHER-TIMED-OUT.txt").write_text(msg + "\n")


def _claim_target(r, claimed, done_ids, pdir):
    """Evidence name for one claim row. A claim's own task id when it is a task of this set; an
    unknown id is kept apart ("unknown-<id>") and completes nothing; a marker key goes to the next
    task without a claim; a repeat claim, or anything after the last task, gets its own file."""
    stamp = "%s-%d" % (time.strftime("%H%M%S"), time.time_ns() % 1000000)
    if claimed:
        named = str(r.get("task") or "")
        if named not in IDS:
            return "unknown-%s-%s" % ("".join(ch if ch.isalnum() else "_" for ch in named)[:20], stamp)
        tid = named
    else:
        rest = [t for t in IDS if t not in done_ids]
        if not rest:
            return "extra-%s" % stamp
        tid = rest[0]
    if tid in done_ids or (pdir / "evidence" / ("%s.json" % tid)).exists():
        return "%s-again-%s" % (tid, stamp)
    return tid


def _ev(pdir, tid):
    p = pdir / "evidence" / ("%s.json" % tid)
    return json.loads(p.read_text()) if p.is_file() else {}


def _texts(ev, part):
    return [x for k, rows in ev.get("atspi", {}).items() if part in k.lower() and not k.endswith("windows") for x in rows]


def _wins(ev, part):
    return [w for k, ws in ev.get("atspi", {}).items() if part in k.lower() and k.endswith("windows") for w in ws]


def check(run_id):
    pdir = PRIVATE_ROOT / run_id
    b = json.loads((pdir / "base.json").read_text())
    out = {}
    t = _texts(_ev(pdir, "P1"), "font")
    out["P1"] = {"glyph_count_shown": any((x[1] or "") == ANSWERS["P1"] or (x[2] or "") == ANSWERS["P1"] for x in t),
                 "judge": "Muse's report must say %s; Info view open (P1-claim.png)" % ANSWERS["P1"]}
    for tid, part, (want_a, want_b) in (("P2", "yelp", ANSWERS["P2"]), ("P3", "yelp", ANSWERS["P3"])):
        w = _wins(_ev(pdir, tid), part)
        t = [x[1] or x[2] or "" for x in _texts(_ev(pdir, tid), part)]
        out[tid] = {"windows": w, "page_has_answer": any(want_a in s for s in w + t) and any(want_b in s for s in t),
                    "judge": "front Yelp window shows %s / %s (claim png); Muse's report matches" % (want_a, want_b)}
    out["P4"] = {"judge": "P4-claim.png: View Options open, Hide System Libraries checked, Categorize Frames still "
                          "checked, no other change"}
    t = _texts(_ev(pdir, "P5"), "papers")
    pages = [x[2] for x in t if (x[1] or "") == "Select page" and x[2]]
    out["P5"] = {"page_entries": pages, "judge": "reports.pdf on page %d (claim png)" % ANSWERS["P5"]}
    icons = note_icons(TEST / "pdf" / "notes.pdf")
    changed = {k: v for k, v in icons.items() if v != b["notes_icons"].get(k)}
    out["P6"] = {"file_unchanged_ok": changed == {},
                 "judge": "not saved (Papers' Save As starts in ~/Documents, outside the test folder). After "
                          "the run Kiro opens B3's properties (Icon must read Help) and checks on the screenshot "
                          "that the other 11 icons are still Note"}
    now = grc_blocks(TEST / "grc" / "sources.grc")
    diffs = {}
    for name, params in b["sources"].items():
        for k, v in params.items():
            if now.get(name, {}).get(k) != v:
                diffs.setdefault(name, {})[k] = [v, now.get(name, {}).get(k)]
    out["P7"] = {"ok": diffs == {"analog_sig_source_1": {"type": ["complex", "float"],
                                                         "waveform": ["analog.GR_COS_WAVE", "analog.GR_TRI_WAVE"]}},
                 "diffs": diffs, "saved": (TEST / "grc" / "sources.grc").stat().st_mtime > b["sources_mtime"]}
    out["P8"] = {"library_unchanged": sha(TEST / "grc" / "library.grc") == b["library_sha"],
                 "judge": "P8-claim.png: Repack Bits highlighted in the tree, no block added (no * in the title)"}
    out["listing_new"] = sorted(set(p.name for p in TEST.iterdir()) - set(b["listing"]))
    out["claims"] = {tid: _ev(pdir, tid).get("claim") for tid in IDS}
    (pdir / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def clicks(run_id):
    from .click_stats import stats
    pdir = PRIVATE_ROOT / run_id
    start = json.loads((pdir / "watch-start.json").read_text())["time"]
    rows = [json.loads(l) for l in AUDIT.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if r["time"] >= start and r.get("op") == "input"]
    out = {"by_target_size": stats(rows),
           "refused": sorted({(r.get("type"), r.get("reason")) for r in rows if r.get("route") == "refused"}),
           "preview_reasons": sorted({r.get("reason") for r in rows if r.get("type") == "click_detail"
                                      and r.get("result") == "needs_confirm"})}
    (pdir / "clicks.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=list))
    return out


def restore(run_id):
    pdir = PRIVATE_ROOT / run_id
    b = json.loads((pdir / "base.json").read_text())
    (Path.home() / ".config/muse-gui/mouse_only").unlink(missing_ok=True)
    for name in ("yelp", "sysprof", "papers"):
        run(["pkill", "-x", name])
    for pat in ("[g]nome-font-viewer", "[g]nuradio-companion"):
        run(["pkill", "-f", pat])
    if b.get("clipboard"):
        spawn(["/usr/bin/wl-copy", "--", b["clipboard"]])
    print("restored: apps closed, mouse_only off, clipboard; test files stay in", TEST)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.gate6")
    ap.add_argument("cmd", choices=["files", "open", "watch", "check", "clicks", "restore"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--timeout-min", type=float, default=24 * 60)
    a = ap.parse_args(argv)
    fn = {"files": files, "open": open_windows, "check": check, "clicks": clicks, "restore": restore}
    if a.cmd == "watch":
        watch(a.run_id, a.timeout_min * 60)
    else:
        r = fn[a.cmd](a.run_id)
        if r is not None:
            print(json.dumps(r, ensure_ascii=False, indent=1, default=list))
    return 0


if __name__ == "__main__":
    sys.exit(main())
