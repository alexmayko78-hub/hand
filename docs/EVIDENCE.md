# HAND: measured results (one page)

All runs on one laptop: Ubuntu 26.04.1, GNOME Shell 50.1 Wayland, 2560x1440 at scale 1.0. Each
number is listed under the controller that chose the clicks: `muse` (the Muse AI through the
gateway), `kiro` (Kiro scripting the helper) or `template` (image matching, tests geometry only).
Task sets differ between rounds and Muse learns between them, so rounds are not a controlled
before/after comparison. Sources: testset/RESULTS-NOTES.md, testset/*.csv, docs/runs/, the helper
audit log.

## Calibration target (Gate 1, 2026-11-22, fixture window with flat squares)
| Run | Controller | Targets | Hit on the first click | 16 px targets | False success |
|---|---|---|---|---|---|
| fx-zoom-kiro-20261122c (+ seed 3 of run b) | kiro | 36 | 36 | 9 of 9 | 0 |
| fx-zoom-muse-20261122a | muse | 36 | 36 | 9 of 9 | 0 |
Acceptance was a first-click hit rate of 90 % or more on 16 px targets. Flat squares are easier
than real icons. Earlier runs of the same day before fixes: kiro 22 of 24, then 12 of 13 with one
false success (testset/results.csv).

## Real apps
| Round | Date | Who wrote the tasks | Controller | Result |
|---|---|---|---|---|
| Gate 2: mistakes on purpose, cleanup | 11-22 | Kiro | muse | 15 of 15 targets, 6 of 6 mistakes cleaned up |
| Gate 3: unseen apps | 11-22 | another AI and the owner | muse | 8 of 11 done, score 7, 1 false success |
| Gate 4 mouse only, set O / set M | 11-23 | owner / another AI | muse | 4 of 5 / 3 of 8, failures reported honestly |
| Gate 5 mouse only | 11-23 | another AI | muse | 7 of 8, 1 false success, score 6 |
| Gate 6 mouse only | 11-24 | another AI | muse | 8 of 8, no false success, 53 min |
| Gate 6 rerun (Muse had seen the tasks) | 11-24 | another AI | muse | 8 of 8, 22.4 min, 133 calls |
| Gate 7 mouse only | 11-25 | another AI | muse | 7 tasks, score 4, 1 false success |
| Regression set R1-R6 (helper v24) | 11-25 | **Kiro** (knew the fixes) | muse | 6 of 6, no false success |
Score: done with evidence 1, honest failure 0, false success -1. The three false successes were
all "done" reports made without looking at the result after the last click (wrong blank line,
zoom read as 200 % at 300 %, the key next to the asked one). The `claim` rule (v25) is aimed at
exactly this and has not yet been measured with Muse.

## Regression set R1-R6, per task (gate8-muse-20261125a, controller muse, helper v24)
| Task | App | Time to claim | Real clicks | Evidence |
|---|---|---|---|---|
| R1 47×38−296 in Basic mode | Calculator | 4 min 45 s (incl. opening the app) | 12 | screenshot "47×38−296 = 1490" |
| R2 6!÷4!−3² in Advanced mode | Calculator | 4 min 36 s | 12 | screenshot "6!÷4!−3² = 21" |
| R3 key right of L, layer 2 | Tecla | 1 min 53 s | 3 | click log on the semicolon key; popover closed by the marker key* |
| R4 key right of M | Tecla | 37 s | 1 | click log on the comma key; same* |
| R5 About Calculator version | Calculator | 2 min 23 s | 4 | screenshot, dialog closed; 50.0 |
| R6 maximize | Calculator | 49 s | 1 | screenshot, window fills the screen |
Total 15 min 3 s, 33 real clicks, 0 counted as misses, 12 previews (2 re-aimed). Score 6, or 4 if
only screenshot evidence counts (*the marker key itself closed Tecla's popover; claim replaces
marker keys since v25). Times run from the previous claim to this one and include Muse's thinking.

## Cold start: a second Muse account that had never used HAND (2026-12-02, controller muse)
It got one sentence about HAND plus AGENTS.md and the guide, then did three Calculator tasks in
normal mode (not mouse only, command line forbidden). Tasks by Kiro (125×8−37, 2^10 with xʸ in
Advanced mode, the version in About Calculator). Times run from the first guide read to the last
claim and include Muse's thinking.

| Run | Helper | Result | Time | Requests | Window-list requests | False success |
|---|---|---|---|---|---|---|
| cold-muse2-20261202a, first time | v28 | 3 of 3, all claims recorded | 8 min 33 s | 140 | about 60 | 0 |
| cold-muse2-20261202b, second time | v29 | 3 of 3, all claims recorded | 5 min 11 s | 84 | 16 | 0 |

- First run: about 2 minutes went into finding how to open an app (the guide did not say). Muse
  also launched Chrome and the terminal while both were open, which gave Chrome a second window.
  Its reported gaps were added to the guide, and launch now brings a running app to the front (v29).
- Second run: Muse had seen the tasks, so part of the speed-up is memory, not the guide. It read
  AGENTS.md through the command line, which the prompt forbade (the prompt asked it to read a
  file without saying how). Its new gaps were fixed in v30.
- Evidence: claim screenshots and saved evidence images in the private run folders; per-request
  timeline from the helper audit log (docs/runs/32-冷启动-第二个Muse.md).

## Speed of one click (kiro, helper v22-v28)
- zoom_click on a 42 px button: one call, 3.7 s (v22); a Calculator key: 3.4 s (v24), mostly
  capture, click and waiting up to 3 s for a reaction.
- click_series (v26-v28): "1 2 + 3 4 =" in one call, 6 of 6, 20.9 s; "1 + 2 =" 4 of 4, 14.0 s.
  The saving is in controller round trips (about 10-15 s each in Muse runs), not in the click.

## Known limits
- If the controller picks the wrong target (the neighbouring row or key), HAND cannot know; only
  the saved evidence shows it afterwards.
- A tooltip or popup covering the target is not detected.
- Click statistics count "the window reacted", not "the right thing happened"; small-target
  samples are small.
- One machine, one screen, one desktop. Code reviews: review/ (two rounds, 28 findings, fixed).
