"""Gate 1 measurement with an outside controller (Muse through its gateway) driving everything itself.

  PYTHONPATH=src python3 -m aimlayer.harness.zoom_external --controller muse --seeds 6,7,8 --run-id R --go

Per seed the harness opens the fixture window (12 red squares, 3 each of 12/16/24/32 px) and waits.
The controller takes its own screenshots, zooms and clicks through /v1/gui/input, and ends the round
with marker key 184 (claims every square is green) or 185 (claims some are not). Nothing about the
true positions reaches the controller. Grading, without the controller's help:
- the fixture's click log is the ground truth; each press is given to the square it landed on, or,
  for a miss, to the nearest square (edge distance), which is noted;
- the helper audit log shows how each click was made (zoom/click_in_zoom vs anything else).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import to_csv
from .hybrid_rig import AUDIT, DONE, FAIL, exec_times
from .runner import Fixture, wait_visible

FOCUS_POINT = (40, 720)     # empty grey: the layout keeps every square 100 px from the screen edges

METHOD = "zoom_marks"
POINTER_TYPES = {"click", "double_click", "right_click", "drag", "move", "scroll"}


def edge_distance(rect, x, y) -> float:
    left, top, w, h = rect
    dx = max(left - x, 0, x - (left + w - 1))
    dy = max(top - y, 0, y - (top + h - 1))
    return (dx * dx + dy * dy) ** 0.5


def attribute(layout: list, presses: list) -> dict:
    """{target id: [(hit, distance px), ...]} in press order. A press on a square belongs to it; a
    miss belongs to the nearest square."""
    out = {t["id"]: [] for t in layout}
    for p in presses:
        if p.get("target"):
            out[p["target"]].append((True, 0.0))
            continue
        best = min(layout, key=lambda t: edge_distance(t["rect"], p["x"], p["y"]))
        out[best["id"]].append((False, round(edge_distance(best["rect"], p["x"], p["y"]), 1)))
    return out


def audit_summary(rows: list) -> dict:
    """What the controller did in one round, from the helper audit rows."""
    s = {"screenshots": 0, "zooms": 0, "zoom_clicks": 0, "refused": 0, "pointer_other": 0,
         "other_ops": 0, "claim": None}
    for r in rows:
        op, typ = r.get("op"), r.get("type")
        if op == "screenshot":
            s["screenshots"] += 1
        elif op != "input":
            s["other_ops"] += 1
        elif r.get("route") == "refused":
            s["refused"] += 1
        elif typ == "zoom":
            s["zooms"] += 1
        elif typ == "click_in_zoom":
            s["zoom_clicks"] += 1
        elif typ in POINTER_TYPES:
            s["pointer_other"] += 1
        elif typ == "key" and r.get("keys") in (DONE, FAIL):
            s["claim"] = "success" if r["keys"] == DONE else "failed"
        else:
            s["other_ops"] += 1
    return s


def records(seed, layout, presses, audit, run_id, controller, evidence) -> list:
    att = attribute(layout, presses)
    claim = audit["claim"]
    via = "audit: zooms=%d zoom_clicks=%d other_pointer=%d refused=%d other_ops=%d presses=%d" % (
        audit["zooms"], audit["zoom_clicks"], audit["pointer_other"], audit["refused"],
        audit["other_ops"], len(presses))
    out = []
    for t in layout:
        tries = att[t["id"]]
        hit = any(h for h, _ in tries)
        first = bool(tries) and tries[0][0]
        claimed = claim == "success"
        notes = "seed claim=%s; presses=%s; %s" % (
            claim or "none", ",".join("hit" if h else "miss@%gpx" % d for h, d in tries) or "none", via)
        if len(tries) > 2:
            notes += "; RULE: more than 2 presses"
        out.append({"datetime": time.strftime("%Y-%m-%dT%H:%M:%S"), "method": METHOD,
                    "target_id": "seed%d-%s" % (seed, t["id"]), "attempts": len(tries), "hit": hit,
                    "first_hit": first, "false_success": claimed and not hit,
                    "verified_by_screenshot": False, "controller": controller, "run_id": run_id,
                    "seed": seed, "size": t["size"],
                    "outcome": "hit" if hit else ("failed" if tries else "not_attempted"),
                    "claimed_success": claimed, "verdict_mismatch": claimed != hit,
                    "evidence": evidence, "notes": notes})
    return out


def fixture_in_front() -> bool:
    from ..a11y import AtspiBackend, foreground
    found, ambiguous = foreground(AtspiBackend())
    return bool(found) and "fixture" in found[0].lower() and not ambiguous


def focus_fixture(desktop) -> bool:
    """A new window may open behind the focused one's focus (GNOME focus-stealing prevention); the
    helper then counts the controller's first click as 'raised another window'. One harness click on
    empty grey, before the round starts and outside the graded presses, brings it to the front."""
    for _ in range(2):
        if fixture_in_front():
            return True
        desktop.click(*FOCUS_POINT)
        time.sleep(1.0)
    return fixture_in_front()


def read_audit(since: float, audit=AUDIT) -> list:
    rows = []
    for line in Path(audit).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            if datetime.fromisoformat(r["time"]).timestamp() >= since:
                rows.append(r)
    return rows


def run_seed(seed, run_id, controller, out_root: Path, src_root: Path, desktop, timeout_s, log=print):
    run_dir = out_root / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    fx = Fixture(seed, run_dir / ("fixture-seed%d" % seed), src_root)
    fx.start()
    try:
        end = time.time() + 15
        while not fx.layout.exists() and time.time() < end:
            time.sleep(0.2)
        layout = fx.targets()
        if not wait_visible(desktop):
            log("seed %d: fixture not visible" % seed)
            return []
        if not focus_fixture(desktop):
            log("seed %d: env_blocked, fixture window not in front after a focus click" % seed)
            return []
        base = fx.click_count()
        start = time.time()
        log("seed %d: open since %s, waiting for 184/185" % (seed, time.strftime("%H:%M:%S")))
        rows = []
        while time.time() < start + timeout_s:
            time.sleep(1.0)
            rows = read_audit(start)
            if audit_summary(rows)["claim"]:
                break
        time.sleep(1.0)
        presses = fx._click_lines()[base:]
    finally:
        fx.stop()
    a = audit_summary(rows)
    since = datetime.fromtimestamp(start, timezone.utc).isoformat()
    until = datetime.now(timezone.utc).isoformat()
    execs = len(exec_times(since, until))
    (run_dir / ("audit-seed%d.jsonl" % seed)).write_text("".join(json.dumps(r) + "\n" for r in rows))
    recs = records(seed, layout, presses, a, run_id, controller, str(run_dir / ("audit-seed%d.jsonl" % seed)))
    for r in recs:
        r["notes"] += "; exec_calls=%d; round_s=%d%s" % (execs, time.time() - start,
                                                        "" if a["claim"] else "; TIMEOUT")
    with (run_dir / "trials.jsonl").open("a", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for r in recs:
        log("%-14s size=%-2d attempts=%d hit=%d first=%d %s" % (
            r["target_id"], r["size"], r["attempts"], r["hit"], r["first_hit"], r["notes"].split("; audit")[0]))
    log("seed %d: %s; exec_calls=%d" % (seed, json.dumps(a), execs))
    return recs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.zoom_external")
    ap.add_argument("--controller", required=True, choices=["kiro", "grok", "muse"])
    ap.add_argument("--seeds", default="6,7,8")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--out", default="testset")
    ap.add_argument("--timeout-min", type=float, default=25)
    ap.add_argument("--go", action="store_true")
    a = ap.parse_args(argv)
    if not a.go:
        print("dry run: --go opens a fullscreen fixture window per seed and waits for the controller")
        return 0
    from ..local_desktop import LocalDesktop
    root = Path(__file__).resolve().parents[2]
    out = Path(a.out)
    recs = []
    with LocalDesktop() as desktop:
        for i, seed in enumerate(int(s) for s in a.seeds.split(",")):
            if i:
                time.sleep(5)
            recs += run_seed(seed, a.run_id, a.controller, out, root, desktop, a.timeout_min * 60)
    if recs:
        print("appended %d rows to results.csv" % to_csv.append_rows(recs, out / "results.csv"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
