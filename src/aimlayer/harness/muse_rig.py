"""Run real-app trials driven by an outside controller (Muse through its gateway) and record them honestly.

What the rig does, with no help from the controller:
- covers the screen with a backdrop (backdrop.py) that shows the current trial and two claim buttons;
- opens a fresh instance of the app (refuses if the app is already running, so no user window is touched);
- takes a screenshot at every controller click it sees in the gateway audit log;
- reads the gateway audit log to count clicks and to check which screenshots (full or region) the
  controller took, so the method used is verified from outside rather than self-reported;
- records the controller's claim (the backdrop button it clicked);
- closes only the instance it opened.
The hit/miss verdict is NOT decided here: someone looks at the saved screenshots afterwards (`judge`
file), and `finalize` turns trials and verdicts into trials.jsonl and results.csv rows.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import to_csv

AUDIT = Path(os.environ.get("AIM_AUDIT_PATH") or Path.home() / ".local/state/muse-gui/audit.jsonl")

# (id, app key, size px, target text, what a hit looks like)
TARGETS = [
    ("T09", "calculator", 28, "the digit 7 button of the Calculator keypad", "the display shows 7"),
    ("T20", "calculator", 16, "the minimise button (leftmost of the three round window buttons, top right) of the Calculator window", "the Calculator window is gone from the screen (minimised)"),
    ("T02", "calculator", 16, "the close X button (rightmost of the three round window buttons, top right) of the Calculator window", "the Calculator window is gone"),
    ("T14", "editor", 16, "the close X button (rightmost window button, top right) of the Text Editor window", "the Text Editor window is gone"),
    ("X01", "editor", 16, "the main menu button (three horizontal lines, top right area) of the Text Editor window", "a menu popover is open"),
]
APPS = {"calculator": (["gnome-calculator"], "gnome-calculator"),
        "editor": (["gnome-text-editor", "--new-window"], "gnome-text-editor")}
METHOD_TEXT = {
    "panorama": "METHOD: PANORAMA (only the 0.5-scale full screenshot, guess the coordinates, click)",
    "five_step": "METHOD: FIVE-STEP (0.5 full shot, then region crop at full resolution, measure inside the crop, convert, click, verify)",
}
FORBIDDEN_OPS = {"find", "a11y", "windows", "windows_activate", "launch", "click_element"}


def plan(order_seed: int = 0) -> list:
    """Every target with both methods, methods alternating which goes first."""
    out = []
    for i, t in enumerate(TARGETS):
        ms = ["panorama", "five_step"] if (i + order_seed) % 2 == 0 else ["five_step", "panorama"]
        out += [(t, m) for m in ms]
    return out


def banner_text(k: int, n: int, target, method: str) -> str:
    return (f"TRIAL {k}/{n}   {METHOD_TEXT[method]}\n"
            f"TARGET: {target[3]}.   Max 2 clicks on the target.\n"
            f"When finished click DONE-SUCCESS (only if you have screenshot evidence it worked) or DONE-FAILED.")


def read_audit(since_epoch: float) -> list:
    rows = []
    if not AUDIT.is_file():
        return rows
    for line in AUDIT.read_text(encoding="utf-8").splitlines()[-4000:]:
        try:
            d = json.loads(line)
            t = datetime.fromisoformat(d["time"]).timestamp()
        except Exception:
            continue
        if t >= since_epoch:
            d["epoch"] = t
            rows.append(d)
    return rows


def is_click(d) -> bool:
    return d.get("op") == "input" and d.get("type") in ("click", "double_click", "right_click")


def is_shot(d) -> bool:
    return d.get("op") == "screenshot"


def in_claim_zone(x, y) -> bool:
    """The backdrop's two DONE buttons sit at the bottom centre (physical pixels on this 2560x1440 screen)."""
    return 980 <= x <= 1580 and 1300 <= y <= 1390


def analyse(audit_rows: list, claim_epoch=None, use_claim_zone: bool = True) -> dict:
    """Count target clicks and check the screenshot pattern from audit rows of one trial.

    A click that follows a pointer move into the DONE-button zone is the controller's claim, not a
    click on the target, however many times it is repeated."""
    rows = sorted(audit_rows, key=lambda d: d["epoch"])
    clicks, last_move = [], None
    for d in rows:
        if d.get("op") == "input" and d.get("type") == "move":
            last_move = (d.get("x"), d.get("y"))
        elif is_click(d):
            if use_claim_zone and last_move is not None and in_claim_zone(*last_move):
                continue
            clicks.append(d)
    first_click_t = clicks[0]["epoch"] if clicks else float("inf")
    shots = [d for d in rows if is_shot(d)]
    return {
        "target_clicks": len(clicks),
        "click_epochs": [round(c["epoch"], 2) for c in clicks],
        "region_shots_before_first_click": sum(1 for s in shots if s.get("region") and s["epoch"] < first_click_t),
        "full_shots_before_first_click": sum(1 for s in shots if not s.get("region") and s["epoch"] < first_click_t),
        "region_shots_total": sum(1 for s in shots if s.get("region")),
        "forbidden_ops": sorted({d["op"] for d in rows if d.get("op") in FORBIDDEN_OPS}),
        "keyboard_ops": sum(1 for d in rows if d.get("op") == "input" and d.get("type") in ("key", "type")),
    }


def reanalyse(run_id: str, out_root: Path) -> None:
    """Recompute click counts and method checks from the saved gateway audit slices."""
    rd = Path(out_root) / "runs" / run_id
    rows = []
    for line in (rd / "pending.jsonl").read_text().splitlines():
        r = json.loads(line)
        slice_path = Path(r["evidence"]) / "gateway-audit.jsonl"
        if slice_path.is_file():
            audit = []
            for l in slice_path.read_text().splitlines():
                d = json.loads(l)
                d["epoch"] = datetime.fromisoformat(d["time"]).timestamp()
                audit.append(d)
            r["audit"] = analyse(audit)
            r["compliance"] = compliance(r["method"], r["audit"])
        rows.append(r)
    (rd / "pending.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def compliance(method: str, a: dict) -> str:
    probs = []
    if method == "panorama" and a["region_shots_total"]:
        probs.append("used region crops in panorama mode")
    if method == "five_step" and not a["region_shots_before_first_click"]:
        probs.append("no region crop before the first click in five_step mode")
    if a["forbidden_ops"]:
        probs.append("used " + ",".join(a["forbidden_ops"]))
    if a["keyboard_ops"]:
        probs.append("keyboard input")
    if a["target_clicks"] > 2:
        probs.append(f"{a['target_clicks']} clicks, limit is 2")
    return "; ".join(probs) if probs else "ok"


class Backdrop:
    def __init__(self, d: Path, src_root: Path):
        self.dir = d
        d.mkdir(parents=True, exist_ok=True)
        self.state = d / "state.json"
        self.events = d / "events.jsonl"
        self.events.unlink(missing_ok=True)
        self.set("starting", False)
        env = dict(os.environ, PYTHONPATH=str(src_root))
        self.log = (d / "backdrop.log").open("wb")
        self.proc = subprocess.Popen([sys.executable, "-m", "aimlayer.harness.backdrop", "--dir", str(d)],
                                     env=env, stdout=self.log, stderr=self.log)

    def set(self, text: str, buttons: bool) -> None:
        self.state.write_text(json.dumps({"banner": text, "buttons": buttons}))

    def claims(self) -> list:
        if not self.events.is_file():
            return []
        return [json.loads(l) for l in self.events.read_text().splitlines() if l.strip()]

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.log.close()


def app_running(match: str) -> bool:
    out = subprocess.run(["pgrep", "-f", f"^{match}|/{match}"], capture_output=True, text=True).stdout.split()
    return bool(out)


def run_trials(run_id: str, out_root: Path, src_root: Path, timeout_s: float, only=None) -> list:
    from ..local_desktop import LocalDesktop
    out_root = Path(out_root)
    rd = out_root / "runs" / run_id
    ev = out_root / "evidence" / run_id
    rd.mkdir(parents=True, exist_ok=True)
    pending_path = rd / "pending.jsonl"
    trials = [(t, m) for (t, m) in plan() if not only or t[0] in only]
    n = len(trials)
    bd = Backdrop(rd / "backdrop", src_root)
    desktop = LocalDesktop()
    done = []
    try:
        time.sleep(4)
        for k, (t, method) in enumerate(trials, 1):
            tid, app, size, text, hit_text = t
            cmd, match = APPS[app]
            tdir = ev / f"{k:02d}-{tid}-{method}"
            tdir.mkdir(parents=True, exist_ok=True)
            rec = {"run_id": run_id, "k": k, "target_id": tid, "size": size, "method": method, "controller": "muse",
                   "target": text, "hit_looks_like": hit_text, "evidence": str(tdir), "snapshots": []}
            if app_running(match):
                rec.update(outcome="env_blocked", notes=f"{match} already running; not touching a user window")
            else:
                bd.set("Preparing the next trial. Do nothing.", False)
                proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                time.sleep(3.5)
                before = desktop.screenshot(0.5)
                (tdir / "before.png").write_bytes(before.png)
                n_events = len(bd.claims())
                t0 = time.time()
                bd.set(banner_text(k, n, t, method), True)
                claim, claim_epoch, seen_clicks = None, None, 0
                while time.time() - t0 < timeout_s:
                    time.sleep(0.5)
                    new = bd.claims()[n_events:]
                    claims = [e for e in new if e["what"] in ("success", "failed")]
                    if claims:
                        claim, claim_epoch = claims[0]["what"], claims[0]["epoch"]
                        break
                    clicks = [d for d in read_audit(t0) if is_click(d)]
                    if len(clicks) > seen_clicks:
                        time.sleep(1.0)          # let the UI react before looking
                        seen_clicks = len(clicks)
                        p = tdir / f"after-click-{seen_clicks}.png"
                        p.write_bytes(desktop.screenshot(0.5).png)
                        rec["snapshots"].append(p.name)
                final = desktop.screenshot(0.5)
                (tdir / "final.png").write_bytes(final.png)
                audit = read_audit(t0 - 0.5)
                (tdir / "gateway-audit.jsonl").write_text(
                    "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in audit), encoding="utf-8")
                a = analyse(audit, claim_epoch)
                rec.update(claim=claim, audit=a, compliance=compliance(method, a),
                           stray_backdrop_clicks=[e for e in bd.claims()[n_events:] if e["what"] == "stray"],
                           duration_s=round(time.time() - t0, 1),
                           outcome="claimed" if claim else "no_claim_timeout")
                if proc.poll() is None:
                    proc.terminate()
                time.sleep(1.0)
            with pending_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            done.append(rec)
            print(f"trial {k}/{n} {tid} {method}: {rec.get('outcome')} claim={rec.get('claim')} "
                  f"clicks={rec.get('audit', {}).get('target_clicks')} compliance={rec.get('compliance')}", flush=True)
        bd.set("FINISHED. Thank you. Do nothing more.", False)
        time.sleep(5)
    finally:
        desktop.close()
        bd.stop()
    return done


def finalize(run_id: str, out_root: Path) -> int:
    """pending.jsonl + verdicts.json -> trials.jsonl and results.csv.

    verdicts.json: {"01-T09-panorama": {"after_click_1": "hit|miss|unknown|none", "final": "hit|miss|unknown", "by": "kiro"}}
    """
    out_root = Path(out_root)
    rd = out_root / "runs" / run_id
    verdicts = json.loads((rd / "verdicts.json").read_text())
    rows = []
    for line in (rd / "pending.jsonl").read_text().splitlines():
        r = json.loads(line)
        key = Path(r["evidence"]).name
        if r["outcome"] == "env_blocked":
            row = {**r, "attempts": 0, "hit": False, "first_hit": False, "claimed_success": False,
                   "false_success": False, "truth_hit": None, "verdict_mismatch": False,
                   "verified_by_screenshot": False, "seed": None}
        else:
            v = verdicts[key]
            clicks = r["audit"]["target_clicks"]
            c1 = v.get("after_click_1")
            hit = v["final"] == "hit" and clicks <= 2 and clicks >= 1
            first = c1 == "hit" and clicks >= 1
            claimed = r["claim"] == "success"
            row = {**r, "attempts": min(clicks, 2) if clicks <= 2 else clicks, "hit": hit, "first_hit": first,
                   "claimed_success": claimed, "false_success": claimed and not hit,
                   "truth_hit": None, "verdict_mismatch": False, "verified_by_screenshot": v["final"] in ("hit", "miss"),
                   "seed": None,
                   "outcome": "hit" if hit else ("failed" if v["final"] == "miss" else "unverified")}
            row["notes"] = (f"real app, fresh instance on a backdrop; claim={r['claim']}; clicks seen in gateway audit={clicks}; "
                            f"method check: {r['compliance']}; verdict by {v.get('by', 'kiro')} from screenshots, "
                            f"independent of the controller's claim")
        row["datetime"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        rows.append(row)
    with (rd / "trials.jsonl").open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    added = to_csv.append_rows(rows, out_root / "results.csv")
    print(f"{len(rows)} trials, {added} rows appended to results.csv")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.muse_rig")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--run-id", default=time.strftime("muse-%Y%m%d-%H%M%S"))
    r.add_argument("--out", default="testset")
    r.add_argument("--timeout", type=float, default=300)
    r.add_argument("--only", default="", help="comma-separated target ids")
    r.add_argument("--go", action="store_true")
    ra = sub.add_parser("reanalyse")
    ra.add_argument("--run-id", required=True)
    ra.add_argument("--out", default="testset")
    f = sub.add_parser("finalize")
    f.add_argument("--run-id", required=True)
    f.add_argument("--out", default="testset")
    sub.add_parser("plan")
    a = ap.parse_args(argv)
    root = Path(__file__).resolve().parents[2]
    if a.cmd == "plan":
        for k, (t, m) in enumerate(plan(), 1):
            print(k, t[0], m, "-", t[3])
        return 0
    if a.cmd == "reanalyse":
        reanalyse(a.run_id, Path(a.out))
        return 0
    if a.cmd == "finalize":
        return finalize(a.run_id, Path(a.out))
    if not a.go:
        print("dry run. The real run covers the screen with a grey backdrop, opens fresh Calculator and Text Editor "
              "windows, and waits for Muse. Use --go.")
        return 0
    run_trials(a.run_id, Path(a.out), root, a.timeout, [x for x in a.only.split(",") if x] or None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
