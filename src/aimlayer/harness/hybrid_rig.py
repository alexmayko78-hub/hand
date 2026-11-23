"""Records for hybrid-control sessions (AT-SPI first, screenshot fallback) run by Muse through the gateway.

  python3 -m aimlayer.harness.hybrid_rig pending  --run-id R --since ISO --until ISO --tasks LX3,TG1,TG3
  python3 -m aimlayer.harness.hybrid_rig finalize --run-id R [--out testset]

pending: cuts the gateway audit log into tasks at the marker keys (183 start, 184 claimed done, 185
claimed failed), counts what each task did, and writes the audit slice and pending.jsonl to the private
directory. finalize: pending.jsonl + verdicts.json (written by the reviewer from the final state) ->
public-safe rows in testset/task-results.csv. Nothing is typed into the CSV by hand.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path

HEADER = ["datetime", "session_method", "task_id", "site", "task_kind", "status", "completed", "claimed_success",
          "false_success", "clicks", "typing_ops", "region_shots", "duration_s", "stopped_by", "notes"]

PRIVATE_ROOT = Path.home() / ".local/share/aimlayer-private"
AUDIT = Path.home() / ".local/state/muse-gui/audit.jsonl"
START, DONE, FAIL = "186:1 186:0", "184:1 184:0", "185:1 185:0"
# 183 (F13) was the start key until 2026-11-21, but GNOME binds it to XF86Tools = open Settings, so
# every start opened or raised the Settings window. 186 (F16) is unbound here (tested). Both count.
START_KEYS = (START, "183:1 183:0")
MARKERS = START_KEYS + (DONE, FAIL)
FORBIDDEN_OPS = ("find", "a11y", "windows_activate", "launch", "click_element")
A11Y_TYPES = ("a11y_act", "focus_app")
SITES = {"LX": ("lxmusic", "answer"), "TG1": ("telegram", "navigate"), "TG": ("telegram", "answer")}


def site_kind(task_id: str):
    from .desk_tasks import TASKS as DESK
    for tid, app, kind, _ in DESK:
        if tid == task_id:
            return (app, kind)
    for prefix in ("TG1", "LX", "TG"):
        if task_id.startswith(prefix):
            return SITES[prefix]
    return ("other", "answer")


def _t(row) -> float:
    return datetime.fromisoformat(row["time"]).timestamp()


def split_tasks(rows: list, task_ids: list) -> list:
    """[(task_id, claim, [rows])]. A task runs from a start marker to the next done/fail marker. A
    claim without a start marker (Muse skipped 186 in Gate 2, 2026-11-22) covers everything since the
    previous claim, or since the first row."""
    out, cur, claim, since_claim = [], None, None, []
    for r in rows:
        keys = r.get("keys") if r.get("op") == "input" and r.get("type") == "key" else None
        if keys in START_KEYS:
            cur = [r]
            continue
        if cur is None:
            since_claim.append(r)
            if keys in (DONE, FAIL):
                if len(out) < len(task_ids):
                    out.append((task_ids[len(out)], "success" if keys == DONE else "failed", since_claim))
                since_claim = []
            continue
        cur.append(r)
        if keys in (DONE, FAIL):
            claim = "success" if keys == DONE else "failed"
            if len(out) < len(task_ids):
                out.append((task_ids[len(out)], claim, cur))
            cur, since_claim = None, []
    return out


def count(rows: list) -> dict:
    """What one task did, from its audit rows."""
    c = {"a11y_acts": 0, "a11y_verified": 0, "a11y_unverified": 0, "a11y_fallbacks": 0,
         "observes": 0, "mouse_clicks": 0, "full_shots": 0, "region_shots": 0, "keyboard_ops": 0,
         "zooms": 0, "zoom_clicks": 0, "zoom_clicks_changed": 0, "zoom_refused": 0,
         "keys_refused": 0, "raw_clicks_refused": 0, "forbidden_ops": []}
    for r in rows:
        op, kind = r.get("op"), r.get("type")
        if op == "input" and r.get("route") == "refused" and kind in ("key", "type"):
            c["keys_refused"] += 1             # key guard: wrong or unnamed window
            continue
        if op == "input" and r.get("route") == "refused" and kind in ("click", "double_click", "right_click"):
            c["raw_clicks_refused"] += 1       # strict_clicks
            continue
        if op in FORBIDDEN_OPS:
            c["forbidden_ops"].append(op)
        elif op == "screenshot":
            c["region_shots" if r.get("region") else "full_shots"] += 1
        elif op == "input" and kind == "a11y_observe":
            c["observes"] += 1
        elif op == "input" and kind == "zoom":
            c["zooms"] += 1
            c["region_shots"] += 1
        elif op == "input" and kind == "click_in_zoom":
            if r.get("route") == "refused":
                c["zoom_refused"] += 1
            else:
                c["zoom_clicks"] += 1
                c["mouse_clicks"] += 1
                c["zoom_clicks_changed"] += int(bool(r.get("changed")))
        elif op == "input" and kind in A11Y_TYPES:
            c["a11y_acts"] += 1
            if r.get("route") == "fallback":
                c["a11y_fallbacks"] += 1
            elif r.get("verified") == "atspi_state" and r.get("after_enter") in (None, "atspi_state"):
                c["a11y_verified"] += 1
            else:
                c["a11y_unverified"] += 1
        elif op == "input" and kind in ("click", "double_click", "right_click", "drag"):
            c["mouse_clicks"] += 1
        elif op == "input" and kind in ("key", "type") and r.get("keys") not in MARKERS:
            c["keyboard_ops"] += 1
    return c


def exec_times(since: str, until: str) -> list:
    """Epochs of shell starts under the Muse daily worker (gateway /v1/exec). The GUI audit log does
    not see them; each command runs a login shell that writes an im-config line to the worker's
    journal. Their content is in the root-only gateway log."""
    import subprocess
    lo = datetime.fromisoformat(since).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    hi = datetime.fromisoformat(until).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    try:
        out = subprocess.run(["journalctl", "-u", "muse-daily-worker", "--since", lo, "--until", hi,
                              "-o", "short-iso", "--no-pager"], capture_output=True, text=True,
                             timeout=20).stdout
    except Exception:
        return []
    return [datetime.fromisoformat(l.split()[0]).timestamp() for l in out.splitlines()
            if "IM_CONFIG_ENTRY" in l]


def pending(run_id: str, since: str, until: str, task_ids: list, audit=AUDIT, root=None,
            execs=None) -> list:
    root = Path(root or PRIVATE_ROOT) / run_id
    root.mkdir(parents=True, exist_ok=True)
    lo, hi = datetime.fromisoformat(since).timestamp(), datetime.fromisoformat(until).timestamp()
    rows = [json.loads(l) for l in Path(audit).read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if lo <= _t(r) <= hi]
    (root / "gateway-audit.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    ex = exec_times(since, until) if execs is None else execs
    recs = []
    tasks = split_tasks(rows, task_ids)
    for k, (tid, claim, trows) in enumerate(tasks):
        site, kind = site_kind(tid)
        a = count(trows)
        t0 = _t(trows[0]) if k else lo                   # execs before the first task count for it
        a["exec_calls"] = sum(1 for e in ex if t0 <= e <= _t(trows[-1]))
        recs.append({"run_id": run_id, "task_id": tid, "site": site, "kind": kind, "method": "hybrid",
                     "claim": claim, "duration_s": round(_t(trows[-1]) - _t(trows[0]), 1), "audit": a})
    (root / "pending.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    return recs


def finalize(run_id: str, out_root, root=None) -> int:
    """verdicts.json: {"LX3": {"status": "completed|failed|blocked|unverified", "by": "kiro",
    "report_overclaim": true|false}}. report_overclaim marks a controller report that called a step
    verified when the audit says it was not; it is recorded, not hidden. Private notes stay private."""
    pdir = Path(root or PRIVATE_ROOT) / run_id
    verdicts = json.loads((pdir / "verdicts.json").read_text())
    rows = []
    for line in (pdir / "pending.jsonl").read_text().splitlines():
        r = json.loads(line)
        v = verdicts[r["task_id"]]
        a = r["audit"]
        claimed = r["claim"] == "success"
        status = v["status"]
        notes = ("controller=muse; run=%s; a11y_acts=%d verified=%d unverified=%d fallbacks=%d "
                 "observes=%d full_shots=%d zoom_clicks=%d refused=%d keys_refused=%d exec_calls=%s; forbidden=%s; report_overclaim=%d; verdict by "
                 "%s from final state and audit" % (run_id, a["a11y_acts"], a["a11y_verified"],
                                      a["a11y_unverified"], a["a11y_fallbacks"], a["observes"],
                                      a["full_shots"], a.get("zoom_clicks", 0),
                                      a.get("zoom_refused", 0), a.get("keys_refused", 0),
                                      a.get("exec_calls", "n/a"),
                                      ",".join(a["forbidden_ops"]) or "none",
                                      int(bool(v.get("report_overclaim"))), v.get("by", "kiro")))
        rows.append({
            "datetime": time.strftime("%Y-%m-%dT%H:%M:%S"), "session_method": "hybrid",
            "task_id": r["task_id"], "site": r["site"], "task_kind": r["kind"], "status": status,
            "completed": int(status == "completed"), "claimed_success": int(claimed),
            "false_success": int(claimed and status == "failed"), "clicks": a["mouse_clicks"],
            "typing_ops": a["keyboard_ops"], "region_shots": a["region_shots"],
            "duration_s": r["duration_s"], "stopped_by": "claim", "notes": notes})
    path = Path(out_root) / "task-results.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if path.is_file():
        with path.open(newline="", encoding="utf-8") as f:
            seen = {(x["session_method"], x["task_id"], x["notes"].split("run=")[1].split(";")[0])
                    for x in csv.DictReader(f) if "run=" in x["notes"]}
    new = [r for r in rows if (r["session_method"], r["task_id"], run_id) not in seen]
    need_header = not path.is_file() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        if need_header:
            w.writeheader()
        w.writerows(new)
    print("%d tasks, %d rows appended to %s" % (len(rows), len(new), path))
    return len(new)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.hybrid_rig")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pending")
    p.add_argument("--run-id", required=True)
    p.add_argument("--since", required=True)
    p.add_argument("--until", required=True)
    p.add_argument("--tasks", required=True)
    f = sub.add_parser("finalize")
    f.add_argument("--run-id", required=True)
    f.add_argument("--out", default="testset")
    a = ap.parse_args(argv)
    if a.cmd == "pending":
        for r in pending(a.run_id, a.since, a.until, a.tasks.split(",")):
            print(r["task_id"], r["claim"], r["duration_s"], json.dumps(r["audit"]))
        return 0
    finalize(a.run_id, Path(a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
