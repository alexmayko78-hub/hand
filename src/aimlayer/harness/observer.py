"""Silent observer for tasks Muse does on the real desktop (no backdrop, no banner, no buttons).

Muse is given the whole task list in one prompt and does everything itself. It marks task boundaries with
function keys that do nothing in Chrome: F2 = starting a task, F4 = finished and succeeded, F8 = finished and
failed. The gateway audit log records those key presses with timestamps, so this observer can cut the audit
log into tasks and count clicks, typing, scrolling and region crops per task, without Muse's help.

The observer never clicks or types. It takes a 0.5-scale screenshot only 1 s after each click Muse made and at
each marker (the same pattern as the first Muse run, which did not disturb Muse). It prints an alert when the audit
log goes silent for 90 s, when a task passes 25 clicks, or when a task runs over 10 minutes. It cannot stop Muse;
the owner stops a run with: pkill -f aimlayer.harness.observer
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from ..desktop import DesktopError
from .muse_rig import FORBIDDEN_OPS, analyse, is_click, read_audit
from .web_rig import PRIVATE_ROOT, TASKS, compliance

MARK_START, MARK_OK, MARK_FAIL = "f2", "f4", "f8"
# evdev codes. Session runs up to 2026-11-19 used F2/F4/F8 (60/62/66). F4 turned out to open the Rime input method's
# schema menu in text fields, so new runs use F13/F14/F15 (183/184/185), which no application or input method uses.
CODES = {"60": MARK_START, "62": MARK_OK, "66": MARK_FAIL, "183": MARK_START, "184": MARK_OK, "185": MARK_FAIL}
SMOKE_TASKS = [("S0", "example", "https://example.com/",
                "Open a new browser tab with Ctrl+T, go to https://example.com/ and say in the chat what the page heading is. Do not close or change any other tab.", "answer")]
# Local desktop apps (no DOM, no browser extension can reach them). The Kugou screenshot is attached by the owner to the Muse chat.
LOCAL_TASKS = [
    ("LX2", "lxmusic", None,
     "The attached screenshot is the liked-songs list of the Kugou Music phone app. In the LX Music desktop app, find the songs of that list whose positions are given in the session text (same title and same main artist as in the screenshot) and add each of them to my favorites list. Say in the chat which three results you chose (title, artist, album or source). When done, leave the favorites list open on screen with the three songs visible.", "answer"),
    ("TG1", "telegram", None,
     "In Telegram Desktop, open the chat called Saved Messages (the chat with myself). Before typing anything, take a screenshot and confirm that the chat title at the top really is Saved Messages. Then send exactly this one message: aim-test-N (N is given in the session text). Leave the chat open on screen with the message visible. Never send anything to any other chat.", "navigate"),
    ("TG3", "telegram", None,
     "In Telegram Desktop, use the search box at the top of the chat list: type AI, and from the results open a GROUP (not a channel, not a bot, not a person) whose name is about AI discussion. Say its name in the chat. Do NOT send any message, do NOT join or leave anything, do NOT open any call.", "answer"),
]
CLICK_ALERT, TIME_ALERT_S, SILENCE_ALERT_S = 45, 900, 90


def marker_of(row: dict):
    """Return 'f2'/'f4'/'f8' if this audit row is a marker key press, else None."""
    if row.get("op") != "input" or row.get("type") != "key":
        return None
    keys = str(row.get("keys", "")).lower().replace(" ", "")
    if ":" in keys or keys.replace(":", "").isdigit():
        pressed = [k.split(":")[0] for k in str(row.get("keys", "")).split() if k.endswith(":1")]
        names = [CODES.get(c) for c in pressed]
        names = [n for n in names if n]
        return names[0] if len(names) == 1 and len(pressed) == 1 else None
    return keys if keys in (MARK_START, MARK_OK, MARK_FAIL) else None


def segment(rows: list) -> list:
    """Cut audit rows into tasks. Returns [{'start': epoch, 'end': epoch|None, 'claim': 'success'|'failed'|None, 'rows': [...]}].

    A task opens at F2 and closes at F4 or F8. A second F2 while a task is open closes the earlier task unfinished.
    Marker key rows themselves are not part of a task's rows."""
    tasks, cur = [], None
    for d in sorted(rows, key=lambda r: r["epoch"]):
        m = marker_of(d)
        if m == MARK_START:
            if cur:
                cur["end"] = d["epoch"]
                tasks.append(cur)
            cur = {"start": d["epoch"], "end": None, "claim": None, "rows": []}
        elif m in (MARK_OK, MARK_FAIL):
            if cur:
                cur["end"] = d["epoch"]
                cur["claim"] = "success" if m == MARK_OK else "failed"
                tasks.append(cur)
                cur = None
        elif cur is not None:
            cur["rows"].append(d)
    if cur:
        tasks.append(cur)
    return tasks


def summarise(seg: dict) -> dict:
    a = analyse(seg["rows"], use_claim_zone=False)
    return a


def observe(run_id: str, method: str, task_list: list, max_minutes: float, poll_s: float = 0.5, sleep=time.sleep, out=print) -> list:
    from ..local_desktop import LocalDesktop
    pdir = PRIVATE_ROOT / run_id
    pdir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    desktop = LocalDesktop()
    snapped = set()
    alerted = set()
    done_ids = set()
    results = []
    outside = []
    last_audit_t = t0
    out(f"observing run {run_id} method={method}, {len(task_list)} task(s). Stop with: pkill -f aimlayer.harness.observer.")
    try:
        while time.time() - t0 < max_minutes * 60:
            sleep(poll_s)
            rows = read_audit(t0 - 0.2)
            if rows:
                last_audit_t = max(last_audit_t, rows[-1]["epoch"])
            segs = segment(rows)
            open_task = segs[-1] if segs and segs[-1]["end"] is None else None
            # screenshots 1 s after each click, and at each marker
            for i, s in enumerate(segs):
                tdir = pdir / f"{i + 1:02d}-{task_list[i][0] if i < len(task_list) else 'extra'}-{method}"
                clicks = [d for d in s["rows"] if is_click(d)]
                for j, c in enumerate(clicks):
                    key = (i, "c", j)
                    if key not in snapped and time.time() - c["epoch"] >= 1.0:
                        snapped.add(key)
                        tdir.mkdir(parents=True, exist_ok=True)
                        try:
                            (tdir / f"after-click-{j + 1:02d}.png").write_bytes(desktop.screenshot(0.5).png)
                        except DesktopError as exc:        # one failed capture must not end the observation
                            out(f"NOTE: could not capture the screen after click {j + 1} of task {i + 1}: {exc}")
                if s["end"] is not None and (i, "end") not in snapped and time.time() - s["end"] >= 0.3:
                    snapped.add((i, "end"))
                    tdir.mkdir(parents=True, exist_ok=True)
                    try:
                        (tdir / "at-end.png").write_bytes(desktop.screenshot(0.5).png)
                    except DesktopError as exc:
                        out(f"NOTE: could not capture the screen at the end of task {i + 1}: {exc}")
            # clicks Muse made outside any F2..F4/F8 window are not counted in any task; say so
            def inside(ep):
                return any(s["start"] <= ep <= (s["end"] if s["end"] is not None else float("inf")) for s in segs)
            for c in [d for d in rows if is_click(d)]:
                if not inside(c["epoch"]) and ("outside", round(c["epoch"], 2)) not in alerted:
                    alerted.add(("outside", round(c["epoch"], 2)))
                    outside.append(round(c["epoch"], 2))
                    out(f"NOTE: a click at {datetime.fromtimestamp(c['epoch']).strftime('%H:%M:%S')} happened outside any task (no F2 marker yet or after F4/F8). It is not counted in a task.")
            # alerts
            if open_task:
                k = len(segs)
                n_clicks = sum(1 for d in open_task["rows"] if is_click(d))
                if n_clicks > CLICK_ALERT and (k, "clicks") not in alerted:
                    alerted.add((k, "clicks"))
                    out(f"ALERT task {k}: {n_clicks} clicks (limit {CLICK_ALERT}). Consider stopping Muse.")
                if time.time() - open_task["start"] > TIME_ALERT_S and (k, "time") not in alerted:
                    alerted.add((k, "time"))
                    out(f"ALERT task {k}: running longer than {TIME_ALERT_S // 60} minutes. Consider stopping Muse.")
            if time.time() - last_audit_t > SILENCE_ALERT_S and ("silence", int(last_audit_t)) not in alerted:
                alerted.add(("silence", int(last_audit_t)))
                out(f"ALERT: no gateway activity for {SILENCE_ALERT_S}s. Muse may be stuck or waiting for you.")
            # report newly finished tasks
            for i, s in enumerate(segs):
                if s["end"] is not None and i not in done_ids and i < len(task_list) and (i, "end") in snapped:
                    done_ids.add(i)
                    a = summarise(s)
                    tid, site, _url, _text, kind = task_list[i]
                    rec = {"run_id": run_id, "k": i + 1, "task_id": tid, "site": site, "kind": kind, "method": method,
                           "controller": "muse", "claim": s["claim"], "stopped_by": "claim" if s["claim"] else "restart",
                           "audit": a, "compliance": compliance(method, a),
                           "duration_s": round(s["end"] - s["start"], 1), "private_dir": str(pdir)}
                    with (pdir / "pending.jsonl").open("a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    results.append(rec)
                    out(f"task {i + 1} {tid}: claim={s['claim']} clicks={a['target_clicks']} typing={a['keyboard_ops']} "
                        f"region_shots={a['region_shots_total']} compliance={rec['compliance']} ({rec['duration_s']}s)")
            if len(done_ids) >= len(task_list):
                out("all tasks finished")
                break
        else:
            out("time limit of the observer reached")
    except KeyboardInterrupt:
        out("stopped by user")
    finally:
        desktop.close()
        (pdir / "outside-clicks.json").write_text(json.dumps(outside))
    return results


def complete_offline(run_id: str, method: str, task_list: list, since_iso: str, out=print) -> list:
    """Fill in tasks missing from pending.jsonl using only the saved gateway audit log (no screenshots).

    For use when the live observer stopped early. The tasks it adds have no after-click screenshots."""
    pdir = PRIVATE_ROOT / run_id
    pending = pdir / "pending.jsonl"
    have = set()
    if pending.is_file():
        have = {json.loads(l)["k"] for l in pending.read_text().splitlines() if l.strip()}
    segs = segment(read_audit(datetime.fromisoformat(since_iso).timestamp()))
    added = []
    for i, s in enumerate(segs):
        if (i + 1) in have or i >= len(task_list) or s["end"] is None:
            continue
        a = summarise(s)
        tid, site, _u, _t, kind = task_list[i]
        rec = {"run_id": run_id, "k": i + 1, "task_id": tid, "site": site, "kind": kind, "method": method,
               "controller": "muse", "claim": s["claim"], "stopped_by": "claim", "audit": a,
               "compliance": compliance(method, a), "duration_s": round(s["end"] - s["start"], 1),
               "private_dir": str(pdir), "note": "completed offline from the audit log; no screenshots taken at the time"}
        with pending.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        added.append(rec)
        out(f"task {i + 1} {tid}: claim={s['claim']} clicks={a['target_clicks']} typing={a['keyboard_ops']} region_shots={a['region_shots_total']} (offline)")
    return added


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aimlayer.harness.observer")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--method", required=True, choices=["panorama", "five_step"])
    ap.add_argument("--tasks", choices=["smoke", "main", "local"], default="main")
    ap.add_argument("--max-minutes", type=float, default=90)
    ap.add_argument("--offline-since", default="", help="ISO time (UTC): fill in missing tasks from the audit log and exit")
    a = ap.parse_args(argv)
    task_list = {"smoke": SMOKE_TASKS, "main": TASKS, "local": LOCAL_TASKS}[a.tasks]
    if a.offline_since:
        complete_offline(a.run_id, a.method, task_list, a.offline_since)
        return 0
    observe(a.run_id, a.method, task_list, a.max_minutes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
