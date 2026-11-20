# Design: Baseline Measurement Harness

## Overview
Local, automated, no gateway. A GTK4 fixture window provides ground truth. A runner drives trials of two methods through the core's `Desktop`, `Locator`, `Verifier`. Logs are JSON lines. A script turns logs into `testset/results.csv`; another prints the summary.

```
src/aimlayer/harness/
  fixture_app.py    GTK4 fixture window (fullscreen, targets 12/16/24/32 px, click log)
  template.py       template Locator + colour-change Verifier for the fixture
  interactive.py    file-based controller protocol for kiro / grok / muse
  panorama.py       old-method runner
  runner.py         trials, interleaving, safety, env_blocked handling
  smoke.py          real-app smoke on new instances
  to_csv.py         logs -> testset/results.csv (append-only)
  summary.py        rates by controller, method and size
  __main__.py       CLI
tests/              unittest: test_to_csv.py, test_summary.py, test_panorama.py, test_layout.py
```
`fixture_app.py`, `summary.py` and `to_csv.py` are good side tasks for Grok through loop (fixed interfaces below). `runner.py`, `panorama.py`, `template.py`, `interactive.py` belong to Kiro.

## Fixture
- Fullscreen on the primary monitor, so the window is always on the captured screen at known window-to-screen offset (0,0). Grey background, targets as flat coloured squares.
- `--layout-seed N` places the targets randomly but reproducibly, keeping a minimum gap. `--layout-out path` writes JSON: `[{"id": "s12_a", "size": 12, "rect": [x, y, w, h]}, ...]` in window pixels.
- `--click-log path`: each click appends `{"t": monotonic, "x": .., "y": .., "target": "s12_a" | null}`.
- A hit target turns green. A miss anywhere changes nothing visible, so a miss is verified by "no colour change plus the click log".
- Closing: `Escape` key is not used by the harness. The runner terminates only the fixture process it started.

## Trial flow
```
for seed in seeds:
    start fixture(seed)                  # new process, new layout file and log
    ensure visible (screenshot shows fixture marker)      -> else env_blocked
    for target in layout:
        for method in interleaved order (alternate which goes first):
            run_method(method, target)   # panorama or aim()
            reset target colour (fixture --reset via a control file, or restart)
            write JSON log line
    stop fixture
```
The Locator never sees the layout file. The template Locator finds squares by colour on the screenshot. Because all targets look alike, the template Locator is told the target's identity through an approximate region hint ("the 12 px square nearest to this point"), which makes the controller's job as hard as the real use: find, then measure. For the coarse step it gets the 0.5 shot, for the measure step the crop.

## Honest limits of the template controller
It tests the geometry of the method (downscaled shot coarse error, crop, conversion, click). It does not test visual judgement. So `controller=template` numbers answer "does the pipeline land clicks accurately" and nothing more. Kiro, Grok or Muse controller runs with the interactive protocol are smaller and labelled separately.

## Interactive protocol
The runner writes `request-<n>.json` (kind: coarse | measure | verify, image paths, target text) and waits for `response-<n>.json` with a point or verdict. The controller (Kiro looking at the images, for example) writes the response. Timeouts yield `unknown`.

## Smoke runs
Launch a new instance (gnome-calculator, nautilus --new-window, gnome-text-editor --new-window), check visibility by screenshot, run a few safe targets such as the Calculator digit button 7 and the new window's own close X, then close only that process. Targets in the "never touch" list from the requirements are skipped and listed in the summary as skipped.

## to_csv and summary
`to_csv.py` reads `testset/runs/<run-id>/trials.jsonl` and appends rows to results.csv:
`datetime,method,target_id,attempts,hit,first_hit,false_success,verified_by_screenshot,notes`.
`target_id` is the fixture target id (e.g. `F-s12-007`) or a `T..` id for smoke runs. Notes: `controller=<name>; run=<id>; seed=<n>; evidence=<path>; verdict_mismatch=<0/1>`.
`summary.py` prints rates per controller, method, size, with n and env_blocked count.

## Trial log schema (one JSON object per line in `testset/runs/<run-id>/trials.jsonl`)
```
run_id, datetime (ISO local), controller ("template"|"kiro"|"grok"|"muse"),
method ("panorama"|"five_step"), target_id (e.g. "s12_0" or "T09"), size (px, int or null), seed (int or null),
outcome ("hit"|"failed"|"unverified"|"capture_failed"|"env_blocked"),
attempts (0-2), hit (bool), first_hit (bool), claimed_success (bool),
false_success (bool), truth_hit (bool or null; fixture click log), verdict_mismatch (bool),
verified_by_screenshot (bool), evidence (folder path), notes (string)
```
A trial counts as *testable* unless outcome is `env_blocked`.

## Testing
Unit tests cover layout reproducibility, CSV generation (header, append-only, env_blocked format), summary maths on a small fixed log, panorama click limits on FakeDesktop. Real-desktop runs are manual-launch automated runs, evidence kept under testset/evidence.
