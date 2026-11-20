"""Run trials on the fixture window: panorama vs five_step, ground truth from the fixture click log."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Optional

from ..core import aim
from ..evidence import Evidence
from ..types import CAPTURE_FAILED, ENV_BLOCKED, HIT, AimResult, Target
from . import template as T
from .panorama import panorama_aim

METHODS = ("panorama", "five_step")


# ---------- pure record logic (unit tested) ----------

def make_record(res: AimResult, method: str, run_id: str, controller: str, size: int, seed: int,
                truth_targets: Optional[list], intended_id: str, evidence: str) -> dict:
    """Combine the screenshot verdict with the fixture click log.

    hit requires screenshot verdict AND ground truth to agree. A claimed success that ground truth
    contradicts is a false success.
    """
    claimed = res.outcome == HIT
    truth_hit = None
    truth_first = None
    if truth_targets is not None:
        first_two = truth_targets[:2]
        truth_hit = intended_id in first_two
        truth_first = bool(first_two) and first_two[0] == intended_id
    blocked = res.outcome == ENV_BLOCKED
    outcome = res.outcome
    notes_extra = []
    if claimed and truth_hit is False:
        # the screenshot said hit but the fixture log says another square was clicked: not a hit anywhere
        outcome = "failed"
        notes_extra.append("screenshot verdict hit contradicted by fixture click log")
    if truth_hit is None:
        hit, first_hit = claimed, claimed and res.first_hit
    else:
        hit = claimed and truth_hit
        first_hit = res.first_hit and bool(truth_first) and hit
    mismatch = truth_hit is not None and (claimed != truth_hit)
    false_success = claimed and truth_hit is False
    # verified means a post-click screenshot supported the final verdict (hit or miss), not just that a click happened
    verified = res.outcome in (HIT, "failed") and bool(res.attempts) and all(
        a.verdict in ("hit", "miss") for a in res.attempts)
    notes = "; ".join(list(res.notes) + notes_extra)
    return {
        "run_id": run_id, "datetime": time.strftime("%Y-%m-%dT%H:%M:%S"), "controller": controller,
        "method": method, "target_id": intended_id, "size": size, "seed": seed, "outcome": outcome,
        "attempts": res.clicks, "hit": hit, "first_hit": first_hit, "claimed_success": claimed,
        "false_success": false_success, "truth_hit": truth_hit, "verdict_mismatch": mismatch,
        "verified_by_screenshot": verified, "evidence": evidence, "notes": notes,
    }


def target_for(layout_targets: list, t: dict) -> Target:
    same = sorted((x for x in layout_targets if x["size"] == t["size"]), key=lambda x: x["rect"][0])
    ordinal = 1 + [x["id"] for x in same].index(t["id"])
    return Target(t["id"], T.target_description(t["size"], ordinal), t["size"])


def method_order(index: int) -> list:
    """Alternate which method goes first so drift in machine state hits both equally."""
    return list(METHODS) if index % 2 == 0 else list(reversed(METHODS))


# ---------- fixture process ----------

class Fixture:
    def __init__(self, seed: int, workdir: Path, src_root: Path):
        self.seed = seed
        self.dir = Path(workdir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.layout = self.dir / "layout.json"
        self.clicks = self.dir / "clicks.jsonl"
        self.control = self.dir / "control"
        self.src_root = src_root
        self.proc: Optional[subprocess.Popen] = None

    def start(self) -> None:
        for p in (self.layout, self.clicks, self.control):
            p.unlink(missing_ok=True)
        env = dict(os.environ, PYTHONPATH=str(self.src_root))
        self.stderr_path = self.dir / "fixture-stderr.log"      # a file, so the pipe can never fill up and stall GTK
        self._stderr = self.stderr_path.open("wb")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "aimlayer.harness.fixture_app", "--layout-seed", str(self.seed),
             "--layout-out", str(self.layout), "--click-log", str(self.clicks),
             "--control", str(self.control)], env=env, stdout=subprocess.DEVNULL, stderr=self._stderr)

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if getattr(self, "_stderr", None):
            self._stderr.close()

    def targets(self) -> list:
        return json.loads(self.layout.read_text())["targets"]

    def click_count(self) -> int:
        return len(self._click_lines())

    def _click_lines(self) -> list:
        if not self.clicks.is_file():
            return []
        rows = [json.loads(l) for l in self.clicks.read_text().splitlines() if l.strip()]
        return [r for r in rows if "event" not in r]

    def clicked_targets_since(self, n: int) -> list:
        return [r.get("target") for r in self._click_lines()[n:]]

    def reset(self, desktop, timeout_s: float = 6.0) -> bool:
        self.control.write_text("reset")
        end = time.time() + timeout_s
        while time.time() < end:
            time.sleep(0.3)
            if not self.control.exists():
                try:
                    shot = desktop.screenshot(scale=0.5)
                except Exception:
                    continue
                # reset is done when no green is left AND the red squares are still on the captured screen
                if not T.find_blobs(shot.png, T.GREEN) and T.find_blobs(shot.png, T.RED):
                    return True
        return False


def wait_visible(desktop, timeout_s: float = 15.0) -> bool:
    """True when the fixture's red squares appear on the captured screen."""
    end = time.time() + timeout_s
    while time.time() < end:
        try:
            if T.find_blobs(desktop.screenshot(scale=0.5).png, T.RED):
                return True
        except Exception:
            pass
        time.sleep(0.7)
    return False


# ---------- run ----------

def run_layout(seed: int, desktop, locator, verifier, run_id: str, out_root: Path, src_root: Path,
               methods=METHODS, go: bool = False, only: Optional[list] = None,
               log: Callable[[str], None] = print) -> list:
    out_root = Path(out_root)
    run_dir = out_root / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    trials_path = run_dir / "trials.jsonl"
    fx = Fixture(seed, run_dir / f"fixture-seed{seed}", src_root)
    records = []
    consecutive_capture_failures = 0
    fx.start()
    try:
        deadline = time.time() + 15
        while not fx.layout.exists() and time.time() < deadline:
            time.sleep(0.2)
        if not fx.layout.exists():
            err = fx.stderr_path.read_text(errors="replace")[-300:] if fx.stderr_path.exists() else ""
            log(f"seed {seed}: fixture did not start {err}")
            return records
        layout_doc = json.loads(fx.layout.read_text())
        layout = layout_doc["targets"]
        if layout_doc.get("scale", 1) != 1:
            log(f"seed {seed}: monitor scale {layout_doc.get('scale')} is not 1.0; v1 fixture runs need scale 1.0, stopping")
            return records
        visible = wait_visible(desktop)
        if not go:
            log(f"seed {seed}: dry run, {len(layout)} targets in layout, fixture visible on screen: {visible}. No clicks.")
            return records
        for i, t in enumerate(layout):
            if only and t["id"] not in only:
                continue
            tgt = target_for(layout, t)
            for method in method_order(i):
                if method not in methods:
                    continue
                ev = Evidence(out_root / "evidence" / run_id, f"seed{seed}-{t['id']}-{method}")
                if not visible:
                    res = AimResult(t["id"], getattr(locator, "controller", "?"), ENV_BLOCKED,
                                    notes=["fixture window not visible on captured screen"])
                    truth = None
                else:
                    before = fx.click_count()
                    fn = panorama_aim if method == "panorama" else aim
                    res = fn(tgt, locator, verifier, desktop, evidence=ev)
                    truth = fx.clicked_targets_since(before)
                    if truth is not None and res.clicks != len(truth):
                        res.notes.append(f"click count {res.clicks} but fixture logged {len(truth)}")
                rec = make_record(res, method, run_id, getattr(locator, "controller", "?"), t["size"], seed,
                                  truth, t["id"], str(ev.dir))
                rec["target_id"] = f"seed{seed}-{t['id']}"
                with trials_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                records.append(rec)
                log(f"{rec['target_id']:>14} {method:<9} {rec['outcome']:<14} attempts={rec['attempts']} "
                    f"hit={int(rec['hit'])} truth={rec['truth_hit']}")
                consecutive_capture_failures = consecutive_capture_failures + 1 if res.outcome == CAPTURE_FAILED else 0
                if consecutive_capture_failures >= 3:
                    log("three capture failures in a row: stopping")
                    return records
                if visible and not fx.reset(desktop):
                    log("fixture did not reset; stopping this layout")
                    return records
    finally:
        fx.stop()
    return records
