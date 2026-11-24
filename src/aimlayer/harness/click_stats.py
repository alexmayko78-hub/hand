"""Click statistics by target size, from the helper audit (click_detail lines, helper v16+).

  PYTHONPATH=src python3 -m aimlayer.harness.click_stats --since 2026-11-24T02:00 [--until ...]

"Target size" is the longer side of the numbered box the click was aimed at (the chosen mark, or
the smallest mark around the point); "none" means the point was in no box. A click "with reaction"
only means the window changed, not that it was the right target; misses are clicks the helper
counted as misses (no reaction, or another app got the click).

From helper v20 a click may carry an AT-SPI read-back. right_target counts clicks whose named
target ("target" in the request) was among the controls that became focused, selected or checked;
target_unknown is everything else with a target (AT-SPI showed nothing, or the controller's own
words for the target did not match a control name). wrong_target is only filled by v20 logs, whose
"wrong" verdicts were mostly right clicks (Gate 6 rerun: 14 of 15); judge those by hand.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AUDIT = Path.home() / ".local/state/muse-gui/audit.jsonl"
BUCKETS = ((0, 16, "<16 px"), (16, 24, "16-23 px"), (24, 40, "24-39 px"), (40, 10 ** 6, ">=40 px"))


def bucket(box):
    if not box:
        return "none"
    side = max(box)
    return next(name for lo, hi, name in BUCKETS if lo <= side < hi)


def stats(rows):
    """rows: audit dicts in time order. Returns {bucket: counts} plus a total."""
    out = {}
    last_preview_zoom = None
    for r in rows:
        if r.get("type") != "click_detail":
            continue
        b = out.setdefault(bucket(r.get("target_box")), {"clicks": 0, "with_reaction": 0, "misses": 0,
                                                       "previews": 0, "re_aimed": 0, "confirmed": 0,
                                                       "right_target": 0, "wrong_target": 0,
                                                       "target_unknown": 0})
        if r.get("result") == "needs_confirm":
            b["previews"] += 1
            if last_preview_zoom == r.get("zoom"):
                b["re_aimed"] += 1          # a second preview for the same zoom: the point was moved
            last_preview_zoom = r.get("zoom")
            continue
        last_preview_zoom = None
        if r.get("clicked"):
            b["clicks"] += 1
            b["confirmed"] += 1 if r.get("confirmed") else 0
            if r.get("counted_as_miss"):
                b["misses"] += 1
            else:
                b["with_reaction"] += 1
            rb = r.get("readback") or {}
            if rb.get("target"):
                b[{True: "right_target", False: "wrong_target"}.get(rb.get("match"), "target_unknown")] += 1
    total = {k: sum(v[k] for v in out.values()) for k in ("clicks", "with_reaction", "misses", "previews",
                                                           "re_aimed", "confirmed", "right_target",
                                                           "wrong_target", "target_unknown")}
    out["total"] = total
    return out


def load(since, until=None, audit=AUDIT):
    rows = [json.loads(l) for l in Path(audit).read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if r.get("time", "") >= since and (until is None or r["time"] <= until)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.click_stats")
    ap.add_argument("--since", required=True, help="UTC ISO time, as in the audit")
    ap.add_argument("--until")
    a = ap.parse_args(argv)
    print(json.dumps(stats(load(a.since, a.until)), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
