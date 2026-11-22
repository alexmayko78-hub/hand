# Tasks: Gate 2

- [x] 1. `cleanup.py`: state snapshot, pure cleanup plan for mistake kinds a to d, executor with
  re-check, mistakes log; unit tests with fixed states (21). Read-only check on the live desktop:
  snapshot 0.04-0.2 s, two idle snapshots give an empty plan; Chrome's tab strip is not readable
  (so a browser tab mistake is reported as incomplete, never guessed). Step handlers come in task 3. [R2]
- [x] 2. `decoy_app.py`: cover, self-raise, new-window, menu and child-process decoys with click logs;
  real test (scripts/decoy_check.py, 2026-11-22): each opens, shows in AT-SPI, does its thing on a
  click on its own button, and closes with nothing left. Plans: new window -> close_new_window, menu
  -> esc, new process -> end_process. present() alone does not raise (focus-stealing prevention);
  hide + re-show does. Teal, not orange: the Ubuntu wallpaper is orange. [R3.2]
- [ ] 3. Cleanup live test on decoys only (no owner windows): each mistake kind provoked and cleaned
  up, checked against the decoy logs and the window list. Browser tab case on a fresh Chrome window
  the layer opens itself, or recorded as not supported. [R2]
- [ ] 4. `doit.py`: route order, fall-through rule, mark-1 rule, attempt count; unit tests. [R1]
- [ ] 5. Helper patch v10 (`do`, cleanup after zoom clicks); dry-run on a baseline copy, deploy,
  recheck old actions; real test on Calculator, Telegram, Files (one target per route). [R1, R2]
- [ ] 6. Gate 2 task set (15 targets, 6 provoked mistakes) with automatic checks; Kiro dry run. [R3]
- [ ] 7. Muse usage notes (docs/15) and Muse prompt; Muse run; results through tools. [R3.4]
