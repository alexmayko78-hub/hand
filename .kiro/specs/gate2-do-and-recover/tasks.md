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
- [x] 3. Cleanup live test on decoys only (scripts/cleanup_check.py, 2026-11-22, evidence in
  testset/runs/cleanup-check-20261122): step handlers in cleanup.make_ops (front window confirmed
  before every key; end_process only for a pid that started during the attempt). Cases: new dialog
  -> Esc closed it; menu -> Esc closed it; new process -> SIGTERM ended it; click on a window behind a
  fresh Calculator -> Calculator brought back. Run 1: 3 of 4 done; the new-process case was marked
  incomplete because refocus checked the front before the compositor handed focus back; refocus now
  waits up to 1.5 s. Then 2 more runs: 4 of 4 done each time, nothing left behind. Browser tab case:
  not supported (Chrome's tab strip is not readable here), reported as incomplete. [R2]
- [x] 4. `doit.py`: route order, fall-through rule, mark-1 rule, attempt count; unit tests (15).
  Added from task 3: the target app must be in front before anything is done (refocus with search,
  else stop). An element pressed once with no effect is never pressed again for that target; a
  later call with `near` goes straight to the screenshot route. a11y_act now returns a tree diff
  when expect is not met, and A11yRoute.check_expect checks an expect after a screenshot click. [R1]
- [x] 5. Helper patch v10 (`do`) deployed straight to the live helper after a backup
  (backup-20261122-182912; owner 2026-11-22: no dry runs on copies). Old actions rechecked
  (screenshot, key, zoom, observe). Real tests:
  - Calculator "7" by name: route atspi, verified.
  - Calculator "8" by point only: first no marks at all (a window border line merged every button
    into one box that was then dropped); marks.py now drops long thin lines first; then route
    screenshot, mark 1 = the button, display read back "78".
  - Calculator main menu by point with a wrong expect: menu opened, Esc closed it, cleanup done,
    logged in mistakes.jsonl.
  - Telegram Saved Messages by name: route atspi, verified selected.
  - Telegram "Add attachment" (focus only): route focus_key. Telegram now opens an attach-type menu
    (Photo or video, Document, ...) instead of the file chooser; `do` stopped (changed, expect not
    met) and the cleanup reported incomplete: Esc does not close this menu. Moving focus to the
    message field closed it; no message was sent.
  Fixed on the way: point-only targets now count attempts per spot (they shared one counter per
  app); a11y press on an editable text field is refused (focus + Enter would send a chat message).
  Not done: cleanup after a raw click_in_zoom (only `do` cleans up); Files not tested. [R1, R2]
- [ ] 6. Gate 2 task set (15 targets, 6 provoked mistakes) with automatic checks; Kiro dry run. [R3]
- [ ] 7. Muse usage notes (docs/15) and Muse prompt; Muse run; results through tools. [R3.4]
