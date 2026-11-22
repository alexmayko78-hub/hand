# Design: Gate 2

## Pieces
- `src/aimlayer/doit.py`: the `do` action. Uses A11yRoute (routes 1 and 2) and ZoomRoute (route 3).
  Pure decision logic (which route next, did anything change) is separate and unit-tested with fakes.
- `src/aimlayer/cleanup.py`: `snapshot_state()` (front window, top-levels per app, app pids, open
  menus/dialogs) and `plan_cleanup(before, after, expect_met)` (pure: returns the steps), plus a small
  executor that runs each step and re-checks. Unit tests cover each mistake kind with fixed states.
- Mistakes log: `~/.local/state/muse-gui/mistakes.jsonl`.
- Helper patch v10: adds `do`; zoom/click_in_zoom also run the cleanup check (so a plain
  click_in_zoom that lands on the wrong window is cleaned up too).
- Harness: `src/aimlayer/harness/decoy_app.py` (GTK4 decoy windows: cover, self-raise, opens a new
  window, starts a child process; each logs its clicks) and a task runner like desk_tasks with
  automatic checks.

## Why these choices
- Fall through only on "nothing changed": a route that half-worked (menu opened, wrong item) must not
  be followed by a second route acting on top of it. Stop and report is safer than stacking actions.
- Auto-click mark 1 only when the controller's point is inside it: in run G a controller point was
  50 px off; in the fixture runs mark 1 was always right. Inside-the-box is a cheap, checkable rule.
- Decoys instead of the owner's apps for provoked mistakes: the ground truth comes from the decoy's
  own log, and nothing of the owner's is at risk.
- Process end only for processes that did not exist before the attempt, matched by pid from AT-SPI
  (`get_process_id`). This is the layer's own action, not the controller using the command line.

## Known risks
- Browser tabs: Chrome exposes its tab strip only with accessibility on. Without it, case d is
  reported as `cleanup=incomplete` instead of guessing with Ctrl+W.
- Esc can mean "cancel" inside some dialogs; it is only sent to a window that the mistake opened.
- Qt popups that ignore Esc (Telegram attach menu, 2026-11-22) are reported as incomplete.
  Moving focus elsewhere closes them; not automated yet.
- Telegram probes (2026-11-22, task 6): focus+Enter/Space opens "Search messages", "Add attachment",
  "Choose emoji..." and "Info"; it does nothing on "Main menu" and "Chat menu". The attach menu and
  the emoji panel ignore Esc and close when their own button is pressed again. Esc in a Telegram
  chat closes the chat.
- A target reached ("done") resets its attempt count; a later do on it is a new task.
- Only `do` cleans up. A raw click_in_zoom still only warns (raised another window).
- A new window that appears late (after the check) is missed. The check waits up to 1.5 s.
