"""CLI: python3 -m aimlayer.harness --controller template --seeds 1,2 --go"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from ..evidence import NullEvidence  # noqa: F401
from . import summary_hook, template as T, to_csv
from .runner import METHODS, run_layout


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness")
    ap.add_argument("--controller", required=True, choices=["template", "template-sim", "kiro", "grok", "muse"],
                    help="who looks at the images (kiro/grok/muse use the interactive protocol)")
    ap.add_argument("--sigma", type=float, default=1.5, help="noise in image pixels for template-sim")
    ap.add_argument("--seeds", default="1")
    ap.add_argument("--methods", default=",".join(METHODS))
    ap.add_argument("--only", default="", help="comma-separated fixture target ids, e.g. s12_0,s16_1")
    ap.add_argument("--run-id", default=time.strftime("run-%Y%m%d-%H%M%S"))
    ap.add_argument("--out", default="testset")
    ap.add_argument("--go", action="store_true", help="actually click (without it: dry run)")
    a = ap.parse_args(argv)

    from ..local_desktop import LocalDesktop
    sigma = a.sigma if a.controller == "template-sim" else 0.0
    root = Path(__file__).resolve().parents[2]
    out = Path(a.out)
    all_records = []
    with LocalDesktop() as desktop:
        for seed in [int(s) for s in a.seeds.split(",")]:
            if a.controller in ("kiro", "grok", "muse"):
                from .interactive import FileLocator
                loc = FileLocator(a.controller, out / "runs" / a.run_id / "requests")
                print(f"waiting for answers in {loc.dir}", flush=True)
            else:
                loc = T.TemplateLocator(sigma=sigma, seed=seed)
            all_records += run_layout(seed, desktop, loc, T.ColourVerifier(), a.run_id, out, root,
                                      methods=a.methods.split(","), go=a.go,
                                      only=[x for x in a.only.split(",") if x] or None)
    if a.go and all_records:
        trials = out / "runs" / a.run_id / "trials.jsonl"
        n = to_csv.append_rows(all_records, out / "results.csv")
        print(f"appended {n} rows to {out / 'results.csv'}")
        summary_hook.print_summary(trials)
    return 0


if __name__ == "__main__":
    sys.exit(main())
