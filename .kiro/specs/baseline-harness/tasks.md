# Tasks: Baseline Measurement Harness

Depends on aim-and-verify-core tasks 1 to 7. **K** = Kiro does it. **G** = Grok does it through loop; Kiro writes the task file and acceptance criteria and accepts the result.

- [x] F1 (G). Fixture window `fixture_app.py` per design.md: fullscreen GTK4, 12/16/24/32 px targets, seeded layout, layout file, click log, hit colour change. Acceptance: starts and stays fullscreen, layout identical for the same seed, click log lines match clicks made with ydotool by a verifier script, unit test for layout generation. [R1]
- [x] F2 (G). `summary.py` per design.md with unit tests on a small fixed log (known expected numbers supplied by Kiro). [R7]
- [x] F3 (G). `testset/target-notes.md`: for each of the 20 targets, what the window looks like and where the control is. Reference only. Review pass over finished Kiro code, opinions only. [Side]
- [x] H1 (K). `to_csv.py` with tests (header, append-only, env_blocked rows, controller in notes). [R6]
- [x] H2 (K). `template.py`: template Locator and colour-change Verifier for the fixture, with tests on saved screenshots. [R3.1, R4]
- [x] H3 (K). `panorama.py` with tests on FakeDesktop. [R2.2]
- [x] H4 (K). `runner.py`: trials, interleaving, fixture lifecycle, ground-truth comparison, env_blocked, safety flags. [R2, R4, R5, R8]
- [x] H5 (K). Dry run (no `--go`): start fixture, screenshot, confirm visibility, report. Then the first 5 real clicks with the owner watching the screen. [R5, R8]
- [x] H6 (K). Template-controller fixture batch (for example 30 layouts x 4 sizes x 2 methods). Generate results.csv and the summary. [R6, R7]
- [x] H7 (K). `interactive.py` and a small Kiro-controlled run (for example 12 targets x 2 methods), results labelled `controller=kiro`. [R3.2]
- [x] H8 (K). `smoke.py`: new-instance smoke on Calculator, Files, Text Editor; skipped targets listed. [R5]
- [x] H10 (K). `muse_rig.py` and `backdrop.py`: real-app trials driven by Muse through the gateway on a covering backdrop, with claims by button, click counts and method checks from the gateway audit log, verdicts from screenshots (docs/runs/08). Rehearsed with a stand-in controller; the real Muse run (muse-20261114a, 10 trials) is done and recorded in testset/RESULTS-NOTES.md. (Code removed 2026-11-23, see git history.)
- [ ] H9. Ask Muse for the independent spot-check on selected trials. Public numbers only after that. [Product steering]
