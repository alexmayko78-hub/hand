"""Smoke test on a freshly opened real app (v1: Calculator only). Not a headline measurement.

Opens a new instance, runs the aim loop on a few safe targets, then closes only the process it started.
There is no ground-truth log for real apps, so the verdict comes from a model looking at the
before and after screenshots, and every row says who that was.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from ..core import aim
from ..evidence import Evidence
from ..types import AimResult, ENV_BLOCKED, Target
from . import to_csv
from .interactive import FileLocator, FileVerifier
from .panorama import panorama_aim
from .runner import make_record

# (target_id, size_px, instruction). Order matters: the close button goes last because it ends the window.
CALCULATOR_TARGETS = [
    ("T09", 28, "the digit button 7 of the Calculator keypad (hit = the display now shows 7)"),
    ("T02", 16, "the window close X in the top-right corner of the Calculator headerbar (hit = the Calculator window is gone)"),
]


def run_smoke(controller: str, run_id: str, out_root: Path, methods=("five_step",)) -> list:
    out_root = Path(out_root)
    req_dir = out_root / "runs" / run_id / "requests"
    trials = out_root / "runs" / run_id / "trials.jsonl"
    from ..local_desktop import LocalDesktop
    records = []
    with LocalDesktop() as desktop:
        for method in methods:
            proc = subprocess.Popen(["gnome-calculator"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                time.sleep(3)
                loc = FileLocator(controller, req_dir)
                ver = FileVerifier(controller, req_dir)
                for tid, size, text in CALCULATOR_TARGETS:
                    ev = Evidence(out_root / "evidence" / run_id, f"{tid}-{method}")
                    tgt = Target(tid, text, size)
                    fn = panorama_aim if method == "panorama" else aim
                    res: AimResult = fn(tgt, loc, ver, desktop, evidence=ev)
                    rec = make_record(res, method, run_id, controller, size, None, None, tid, str(ev.dir))
                    rec["notes"] = ("real app smoke, fresh Calculator instance; verdict from the controller looking at "
                                    "screenshots, no ground-truth log; " + rec["notes"]).strip("; ")
                    with trials.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    records.append(rec)
                    print(f"{tid} {method} {rec['outcome']} attempts={rec['attempts']}", flush=True)
            finally:
                if proc.poll() is None:      # close only the instance this script started
                    proc.terminate()
    return records


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.smoke")
    ap.add_argument("--controller", required=True, choices=["kiro", "grok", "muse"])
    ap.add_argument("--run-id", default=time.strftime("smoke-%Y%m%d-%H%M%S"))
    ap.add_argument("--methods", default="five_step")
    ap.add_argument("--out", default="testset")
    ap.add_argument("--go", action="store_true")
    a = ap.parse_args(argv)
    if not a.go:
        print("dry run: would open a new Calculator and click its 7 button and its close X. Use --go.")
        return 0
    recs = run_smoke(a.controller, a.run_id, Path(a.out), tuple(a.methods.split(",")))
    n = to_csv.append_rows(recs, Path(a.out) / "results.csv")
    print(f"appended {n} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
