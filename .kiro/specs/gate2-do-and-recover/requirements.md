# Requirements: Gate 2, one "do" action that picks its route and cleans up after mistakes

Owner decisions 2026-11-22: strict acceptance (real environments are more complex); no yield-to-user;
cleanup option B (the layer closes or restores whatever its own mistake opened, and logs the mistake
so it can be improved; the owner is not left a mess). Builds on .kiro/specs/hybrid-control.

## R1 One action
R1.1 A new input action `do` takes: the app, the target (name / name_contains / role, as a11y_act), the
action (press, menu, type), an `expect`, and optionally `near` (a point on a screenshot the controller
took, with that shot's width and height).
R1.2 The layer tries the routes in this order and reports which one it used:
  1. AT-SPI action on the element;
  2. AT-SPI focus plus a key (Enter, or Space), for focus-only elements;
  3. screenshot: zoom at `near`, click a numbered mark.
R1.3 It moves to the next route only when the previous one did nothing: element not found, no usable
action, or the action ran and nothing changed (no tree change, no pixel change, no new window). If a
route changed something but `expect` is not met, it stops and reports. It never presses twice
because the first press "probably" missed.
R1.4 Screenshot route: the layer clicks mark 1 on its own only when the `near` point lies inside mark
1's box. Otherwise it returns the zoom image and marks, and the controller chooses with click_in_zoom.
R1.5 At most two clicks per target, as before. The AT-SPI and focus routes count as one attempt each.
R1.6 The result is `verified=atspi_state` only when `expect` was met. Without `expect` the result is
`verified=none`, and the reply says so.

## R2 Clean up after a mistake (option B)
R2.1 Before each attempt the layer records: the front window, the list of top-level windows of every
app, the list of running apps (with process ids), and the open menus and dialogs of the target app.
R2.2 After the attempt it compares. A mistake is any of these that `expect` does not explain:
  a. another app's existing window came to the front;
  b. a new window, dialog, menu or popover appeared;
  c. a new app process started;
  d. a new tab opened, or the page of an existing tab changed, in a browser window.
R2.3 Cleanup, in this order, each step checked before the next:
  - b: Esc to that new window only (front window confirmed first); if it is still there, close it
    with Ctrl+W if it is a tab or document window of the target app;
  - c: end only that new process (it did not exist before the attempt);
  - d: Ctrl+W for a new tab, browser Back for a changed page; only when AT-SPI shows the tab list or
    the page title, so the layer knows exactly which tab it is acting on;
  - a: bring the target app back to the front (focus_app).
R2.4 Hard limits:
  - never close, move or type into a window or tab that existed before the attempt, except the Back
    and Ctrl+W steps of R2.3 d on the one tab the mistake changed or opened;
  - never press F4 or Alt+F4 (the owner's input method reacts to F4);
  - never use the clipboard for cleanup;
  - if the layer cannot tell exactly what changed, it does not guess: it stops, takes a screenshot and
    reports `cleanup=incomplete` with the reason.
R2.5 After cleanup the layer checks that the state matches the "before" record (front window, window
list, process list) and reports `cleanup=done` or `cleanup=incomplete`.
R2.6 Every mistake and every cleanup step is written to a mistakes log (one JSON line each: time, app,
target, route, what changed, what was done, final check), so it can be studied and fixed later.

## R3 Measurement (Gate 2 acceptance, strict)
R3.1 About 15 targets in 4 to 5 apps, at least 4 per route type (AT-SPI action, focus plus key,
screenshot only).
R3.2 At least 6 provoked mistakes, caused by the harness with its own decoy windows (a window placed
over the target, a window that raises itself, a button that opens a new window or a new process).
Decoys log their own clicks, so the ground truth does not depend on the controller.
R3.3 Pass when all of these hold:
  - at least 14 of 15 targets done with evidence (read-back or screenshot); the rest reported as failed;
  - every provoked mistake is either cleaned up or reported as `cleanup=incomplete`; at least 5 of 6
    are cleaned up by the layer itself;
  - zero false successes; zero actions on the owner's pre-existing windows; zero targets with more
    than two clicks; zero keystrokes into a wrong window. Any one of these fails the gate.
R3.4 Muse runs the set through the gateway with only `/v1/gui/*`. Results go to the CSV through tools.
