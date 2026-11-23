"""Gate 1 measurement: one-shot hit rate of the screenshot fallback as Muse uses it (live helper:
0.5 screenshot -> zoom with numbered marks -> click_in_zoom), on the fixture window, whose own click
log is the ground truth.

  PYTHONPATH=src python3 -m aimlayer.harness.zoom_fixture --controller kiro --seeds 1,2 --run-id R --go

File protocol (testset/runs/R/requests/):
1. per seed the harness writes full-<seed>.png (the 0.5 screenshot) and coarse-<seed>.json with the
   target descriptions; the controller answers coarse-<seed>.resp.json:
   {"points": {"t1": [x, y] or null, ...}} in pixels of that image.
2. per attempt it writes zoom-<n>.png (marks drawn) and zoom-<n>.json (marks); the controller answers
   zoom-<n>.resp.json: {"mark": n} or {"x": .., "y": ..} (zoom pixels) or {"none": true}.
At most two clicks per target; the helper itself refuses a repeated point. Nothing about the true
target position reaches the controller.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import socket
import sys
import time
from pathlib import Path

from . import to_csv
from . import template as T
from .runner import Fixture, wait_visible

SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid()), "muse-gui/helper.sock")
METHOD = "zoom_marks"


def helper(**req):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(120)
    s.connect(SOCK)
    s.sendall(json.dumps(req).encode() + b"\n")
    buf = b""
    while not buf.endswith(b"\n"):
        c = s.recv(1 << 20)
        if not c:
            break
        buf += c
    s.close()
    return json.loads(buf)


def helper_one(action):
    r = helper(op="input", actions=[action])
    if r.get("status") != 200:
        raise RuntimeError("helper: %s" % r.get("error"))
    return r["result"]["results"][0]


def wait_answer(path: Path, timeout_s: float = 900.0):
    end = time.time() + timeout_s
    while time.time() < end:
        if path.exists():
            try:
                return json.loads(path.read_text())
            except json.JSONDecodeError:
                pass
        time.sleep(0.4)
    raise TimeoutError("no answer in %s" % path.name)


def describe_targets(layout):
    """[(key, target dict, description)] with keys t1.. in layout order."""
    out = []
    for k, t in enumerate(layout, 1):
        same = sorted((x for x in layout if x["size"] == t["size"]), key=lambda x: x["rect"][0])
        ordinal = 1 + [x["id"] for x in same].index(t["id"])
        out.append(("t%d" % k, t, T.target_description(t["size"], ordinal)))
    return out


def record(seed, t, run_id, controller, attempts, truth, results, evidence):
    hit = bool(truth) and truth[-1] == t["id"]
    first_hit = bool(truth) and truth[0] == t["id"] and len(truth) >= 1 and attempts >= 1 and \
        results[0].get("acted") and truth[:1] == [t["id"]]
    # The controller makes no success claim in this harness; "changed" is only the helper's reaction
    # hint (a crash dialog over the target also "changes"), so it is kept as a note, not a claim.
    claimed = False
    reacted = bool(results) and bool(results[-1].get("changed"))
    outcome = "hit" if hit else ("failed" if attempts else "unverified")
    return {"datetime": time.strftime("%Y-%m-%dT%H:%M:%S"), "method": METHOD,
            "target_id": "seed%d-%s" % (seed, t["id"]), "attempts": attempts, "hit": hit,
            "first_hit": first_hit, "false_success": bool(claimed and not hit),
            "verified_by_screenshot": False, "controller": controller, "run_id": run_id, "seed": seed,
            "size": t["size"], "outcome": outcome, "claimed_success": bool(claimed),
            "verdict_mismatch": bool(claimed) != hit, "evidence": evidence,
            "notes": "reacted=%d; truth=%s; marks=%s; refused=%s" % (int(reacted),
                ",".join(x or "none" for x in truth) or "no click",
                ",".join(str(r.get("mark")) for r in results if r.get("acted")) or "-",
                ",".join(r.get("reason", "") for r in results if r.get("route") == "refused") or "-")}


def run_seed(seed, run_id, controller, out_root: Path, src_root: Path, desktop, log=print):
    run_dir = out_root / "runs" / run_id
    req = run_dir / "requests"
    req.mkdir(parents=True, exist_ok=True)
    ev_dir = out_root / "evidence" / run_id
    ev_dir.mkdir(parents=True, exist_ok=True)
    fx = Fixture(seed, run_dir / ("fixture-seed%d" % seed), src_root)
    recs = []
    fx.start()
    try:
        end = time.time() + 15
        while not fx.layout.exists() and time.time() < end:
            time.sleep(0.2)
        layout = fx.targets()
        if not wait_visible(desktop):
            log("seed %d: fixture not visible" % seed)
            return recs
        time.sleep(1.0)
        shot = helper(op="screenshot", scale=0.5)["result"]
        (req / ("full-%d.png" % seed)).write_bytes(base64.b64decode(shot["png_base64"]))
        targets = describe_targets(layout)
        (req / ("coarse-%d.json" % seed)).write_text(json.dumps(
            {"image": "full-%d.png" % seed, "image_size": [shot["width"], shot["height"]],
             "targets": {k: d for k, _, d in targets},
             "answer_file": "coarse-%d.resp.json" % seed,
             "answer_format": '{"points": {"t1": [x, y] or null, ...}}'}, indent=1))
        log("seed %d: waiting for coarse points" % seed)
        coarse = wait_answer(req / ("coarse-%d.resp.json" % seed))["points"]
        n = len(list(req.glob("zoom-*.json")))
        for key, t, desc in targets:
            pt = coarse.get(key)
            results, attempts, truth = [], 0, []
            base = fx.click_count()
            if pt is not None:
                for attempt in (1, 2):
                    n += 1
                    z = helper_one({"type": "zoom", "x": pt[0], "y": pt[1],
                                    "shot_width": shot["width"], "shot_height": shot["height"]})
                    stem = "zoom-%04d" % n
                    (req / (stem + ".png")).write_bytes(base64.b64decode(z["png_base64"]))
                    (ev_dir / ("seed%d-%s-a%d-zoom.png" % (seed, t["id"], attempt))).write_bytes(
                        base64.b64decode(z["png_base64"]))
                    (req / (stem + ".json")).write_text(json.dumps(
                        {"target": desc, "attempt": attempt, "image": stem + ".png",
                         "marks": z["marks"], "answer_file": stem + ".resp.json",
                         "answer_format": '{"mark": n} or {"x": .., "y": ..} or {"none": true}'}, indent=1))
                    ans = wait_answer(req / (stem + ".resp.json"))
                    if ans.get("none"):
                        break
                    act = {"type": "click_in_zoom", "zoom": z["zoom"]}
                    act.update({"mark": ans["mark"]} if "mark" in ans else {"x": ans["x"], "y": ans["y"]})
                    c = helper_one(act)
                    for k in range(3):          # previews (v15): the controller sees the cross first
                        if c.get("result") != "needs_confirm":
                            break
                        pstem = "%s-preview%d" % (stem, k + 1)
                        (req / (pstem + ".png")).write_bytes(base64.b64decode(c["preview_png_base64"]))
                        (req / (pstem + "-closeup.png")).write_bytes(base64.b64decode(c["closeup_png_base64"]))
                        (req / (pstem + ".json")).write_text(json.dumps(
                            {"target": desc, "reason": c["reason"], "image": pstem + ".png",
                             "closeup": pstem + "-closeup.png", "answer_file": pstem + ".resp.json",
                             "answer_format": '{"confirm": true} or {"mark": n} or {"x": .., "y": ..} or {"none": true}'},
                            indent=1))
                        ans2 = wait_answer(req / (pstem + ".resp.json"))
                        if ans2.get("none"):
                            break
                        act2 = {"type": "click_in_zoom", "zoom": z["zoom"]}
                        act2.update({k2: ans2[k2] for k2 in ("confirm", "mark", "x", "y") if k2 in ans2})
                        c = helper_one(act2)
                    results.append(c)
                    if c.get("acted"):
                        attempts += 1
                        if c.get("after"):
                            (ev_dir / ("seed%d-%s-a%d-after.png" % (seed, t["id"], attempt))).write_bytes(
                                base64.b64decode(c["after"]["png_base64"]))
                    time.sleep(0.4)
                    truth = fx.clicked_targets_since(base)
                    if truth and truth[-1] == t["id"]:
                        break
            rec = record(seed, t, run_id, controller, attempts, truth, results,
                         str(ev_dir / ("seed%d-%s" % (seed, t["id"]))))
            with (run_dir / "trials.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            recs.append(rec)
            log("%-14s size=%-2d attempts=%d hit=%d first=%d truth=%s" % (
                rec["target_id"], t["size"], attempts, rec["hit"], rec["first_hit"], rec["notes"]))
            if not fx.reset(desktop):
                log("fixture did not reset; stopping")
                return recs
    finally:
        fx.stop()
    return recs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.zoom_fixture")
    ap.add_argument("--controller", required=True, choices=["kiro", "grok", "muse"])
    ap.add_argument("--seeds", default="1")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--out", default="testset")
    ap.add_argument("--go", action="store_true")
    a = ap.parse_args(argv)
    if not a.go:
        print("dry run: --go opens a fullscreen fixture window and clicks through the live helper")
        return 0
    from ..local_desktop import LocalDesktop
    root = Path(__file__).resolve().parents[2]
    out = Path(a.out)
    recs = []
    with LocalDesktop() as desktop:
        for seed in [int(s) for s in a.seeds.split(",")]:
            recs += run_seed(seed, a.run_id, a.controller, out, root, desktop)
    if recs:
        print("appended %d rows to results.csv" % to_csv.append_rows(recs, out / "results.csv"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
