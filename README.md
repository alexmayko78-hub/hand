# Wayland Aim Layer (working title)

> **Out of date (2026-11-23).** Gates 1-3 have been measured (see docs/00 and testset/RESULTS-NOTES.md). This README still describes only the first part (the screenshot aim loop). The project now also drives apps through AT-SPI, with zoom + click_in_zoom as the screenshot fallback. For the current direction and status, read docs/00-当前方向与进度.md. A new English README is part of the submission work.

An aim-and-verify layer for screenshot-based mouse control on GNOME Wayland desktops.

When an AI agent can only see a desktop through screenshots and click through a virtual mouse, small targets get missed by a few pixels, and the agent often cannot tell it missed. This project packages a field-tested aiming method into a reusable layer:

1. Coarse-locate the target on a downscaled full screenshot
2. Crop the target region at full resolution
3. Measure the point inside the crop and convert back to screen coordinates
4. Click, bundled with a verification screenshot
5. Verify from the screenshot; stop and report honestly after two misses

Status: v1 in development (started 2026-11-14). The aim loop and the local desktop adapter are implemented and unit-tested. The measurement harness runs on a purpose-built fixture window. **No accuracy numbers are published yet.** Numbers appear in testset/results.csv only after a measured run, always labelled with who controlled the run.

## Controllers (who looks at the screenshots)
The layer does not decide what to click. A *controller* looks at images and gives points: `template` (deterministic colour matching; tests the geometry pipeline only), `template-sim<σ>` (the same with simulated looking noise, a simulation and labelled as such), or a model (`kiro`, `grok`, `muse`) through a file protocol. Every row in results.csv names its controller, and a number is only ever reported under the controller that produced it.

## How the layer works
`src/aimlayer/core.py` runs the loop; `coords.py` holds the conversions; `local_desktop.py` takes screenshots (xdg-desktop-portal) and clicks (ydotool) on this machine's GNOME Wayland session. A hit is only reported when a post-click screenshot supports it, there are at most two clicks per target, and a second click must re-measure from a fresh crop. The rules are written in `.kiro/steering/honesty-and-retry-rules.md`.

## Measuring
The harness (`src/aimlayer/harness/`) opens a fullscreen fixture window with 12, 16, 24 and 32 px targets. The fixture writes its own click log, which is the ground truth. It runs the old method (guess from the 0.5 panorama) against the five-step method and generates `testset/results.csv` from structured logs; nobody types rows by hand.

```
PYTHONPATH=src python3 -m unittest discover -s tests          # offline tests
PYTHONPATH=src python3 -m aimlayer.harness --controller template --seeds 1,2,3          # dry run, no clicks
PYTHONPATH=src python3 -m aimlayer.harness --controller template --seeds 1,2,3 --go    # real clicks, takes over the pointer
```
Running with `--go` moves the real pointer and clicks. Leave the mouse alone while it runs.

For an outside controller (Muse through its gateway) on real apps, `aimlayer.harness.muse_rig` (removed 2026-11-23; in git history) covers the screen with a backdrop, opens fresh Calculator and Text Editor windows, takes the controller's claim from a button, and checks click counts and the screenshots used against the gateway's audit log. See docs/runs/08.

## How it was built
Specs, steering and the core implementation were written with Kiro (`.kiro/`). Side tasks (the fixture window, the summary script) were implemented by Grok CLI through a bounded task loop, with Kiro writing the task and acceptance criteria and accepting the result; the task files are in `tasks-grok/`.

## Disclosure - pre-existing code
This project optimises and builds upon the owner own pre-existing gateway helper:
- base/muse-gui-helper.reference.py - copy of the live helper of the owner local agent gateway (region-crop screenshot feature added 2026-11-13). Reference only; the live original is untouched.
- base/crop-fix.patch.py - the 2026-11-13 patch that added region cropping.
New work in this repository (specs, the layer in src/, the test set) is created during the Kiroween 2026 submission window with Kiro, with Grok CLI assisting on side tasks.

## Layout
- docs/ - current direction and status (00), credit/model policy, submission checklist, research notes, AT-SPI probe, Muse usage; old run prompts in docs/runs/
- base/ - pre-existing code copies (reference; do not edit the originals)
- src/ - the v1 layer (lands during main development)
- testset/ - fixed target set + measurement records
- .kiro/ - Kiro specs / steering / hooks (created through real Kiro sessions)

## License
To be decided by the owner before the repo goes public (MIT suggested).
