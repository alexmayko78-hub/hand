# Requirements: Baseline Measurement Harness

## Introduction
We measure whether the five-step method beats the old method before claiming anything. Tests run automatically on this machine's desktop session (local screenshot and ydotool; no gateway, no Muse in the loop).

Two kinds of runs:
1. **Fixture runs (main numbers).** A purpose-built GTK4 fixture window shows small targets of known size and position (12, 16, 24, 32 px). The fixture writes every click to its own log, which is the ground truth. The harness runs many trials of **panorama** (old way: guess from the 0.5 screenshot, click) versus **five_step** (the core loop).
2. **Real-app smoke runs.** A few targets from `testset/targets.csv` on freshly opened instances of Calculator, Files and Text Editor only. They show the method works outside the fixture. Small sample, not the headline.

Dangerous or irreversible targets are never clicked: windows the user already has open, real Chrome tabs, Wi-Fi toggles, extension icons, Software and Calendar.

## Requirements

### R1. Fixture window
Acceptance criteria:
1. THE fixture SHALL be a GTK4 app that opens fullscreen on the primary monitor and draws square target buttons of 12, 16, 24 and 32 px at known positions, with a visible label-free body and a neutral background.
2. THE fixture SHALL accept a `--layout seed` option so positions differ between trials without changing the sizes.
3. WHEN a click lands, THE fixture SHALL append a JSON line to its log file: monotonic time, click position in window pixels, and which target (if any) was hit.
4. WHEN a target is hit, THE fixture SHALL change that target's colour, so the screenshot shows the result.
5. THE fixture SHALL write a layout file with each target's id, size and rectangle, readable by the harness for ground truth only, never passed to the Locator.

### R2. Trials and methods
Acceptance criteria:
1. A trial SHALL be one target in one layout with one method.
2. **panorama**: one 0.5 screenshot, one coordinate guess from the Locator, click, verify. At most 2 clicks, a second only after a miss from a fresh 0.5 shot. No crop, no re-measure.
3. **five_step**: the core loop (spec aim-and-verify-core), at most 2 clicks.
4. Both methods SHALL use the same Locator for a given run, so the comparison isolates the method.
5. THE harness SHALL interleave methods per layout and target (A then B on the same layout), and reset the fixture between trials.

### R3. Controllers
Acceptance criteria:
1. THE harness SHALL support a `template` Locator that finds targets by deterministic image matching on the screenshot. It tests the geometry pipeline (scaling, crop, conversion, click), not visual judgement, and its results SHALL be labelled `controller=template`.
2. THE harness SHALL support an interactive controller protocol: it writes the images and a request file, and waits for a point (and, in real-app smoke runs, a verdict) to be written back by Kiro, Grok or Muse. In fixture runs the hit verdict is the objective colour rule of R4, not the controller's opinion. Results SHALL be labelled with the actual controller. A controller that does not answer in time yields `unverified`, never `env_blocked`, and stale answer files SHALL be refused.
3. THE harness SHALL refuse to start a run without a controller label.

### R4. Verification
Acceptance criteria:
1. THE Verifier SHALL decide hit or miss by comparing the before and after screenshots (a green square of the target's size appeared). A square that was already green before the click SHALL NOT count.
2. For fixture runs, THE harness SHALL also compare the verdict with the fixture click log. A disagreement SHALL be recorded as `verdict_mismatch` in notes and SHALL appear in the run summary.
3. `false_success` SHALL be 1 when the method or controller claimed success and ground truth says miss. In that case `hit` is 0 and `outcome` is recorded as `failed`, never `hit`. `verified_by_screenshot` is 1 only when a post-click screenshot supported the final verdict.

### R5. Environment blocking
Acceptance criteria:
1. THE harness SHALL confirm with a screenshot that the target is visible before the first click.
2. IF the window cannot be shown or focused after launch and the allowed preparation steps, THEN the trial SHALL be recorded as `env_blocked` with the reason, attempts 0, and nothing SHALL be clicked.
3. FOR smoke runs, THE harness SHALL open a new instance of the app and close only that instance.
4. THE harness SHALL NOT interact with any window that existed before the run began.

### R6. Records
Acceptance criteria:
1. EACH trial SHALL produce a structured JSON log line with: run id, controller, method, target id, layout seed, attempts, hit, first_hit, false_success, outcome, ground truth (fixture runs), and image paths.
2. Before and after screenshots for each attempt SHALL be saved under `testset/evidence/<run-id>/`.
3. `testset/results.csv` SHALL be generated from the logs by a script, with the existing header `datetime,method,target_id,attempts,hit,first_hit,false_success,verified_by_screenshot,notes`. `controller=<name>` SHALL be the first item in notes. The file is append-only.
4. `env_blocked` rows SHALL have attempts 0, hit 0, verified_by_screenshot 0, and notes that contain `env_blocked:` and the reason right after the controller item.
5. Nobody SHALL type rows by hand.
6. Generating the CSV twice from the same log SHALL NOT duplicate rows.

### R7. Summary
Acceptance criteria:
1. THE summary script SHALL print, per controller and per method, first-click hit rate, two-click hit rate, false-success rate, each with its n, with env_blocked trials counted separately.
2. THE summary SHALL also break the rates down by target size (12, 16, 24, 32).
3. THE summary SHALL list any `verdict_mismatch` trials.

### R8. Safety
Acceptance criteria:
1. THE harness SHALL require `--go` to click anything.
2. THE harness SHALL stop on a keyboard interrupt, and after three consecutive capture failures.
3. THE harness SHALL only click inside the fixture window or inside smoke-test windows it opened itself.
4. THE harness SHALL send no keyboard text.

## Out of scope
Muse gateway runs (an independent spot-check done by Muse later), other desktops, other machines.
