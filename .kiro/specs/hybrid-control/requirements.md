# Requirements: Hybrid control (AT-SPI first, screenshot fallback)

Owner decision 2026-11-20; current direction and the remaining gates in docs/00-当前方向与进度.md. Probe results: docs/14-AT-SPI实测-20261120.md.

## R1 Observe
R1.1 The layer lists the elements of the active window: role, name, a label built from the content of unnamed clickable rows, text of text fields (passwords masked), usable actions, and notable states.
R1.2 Only elements that are showing are listed. Hidden subtrees are skipped.
R1.3 Each listed element gets a short ref that is valid only for that snapshot.

## R2 Act
R2.1 Actions: press, menu (context menu), type (write text, with optional Enter).
R2.2 The target is resolved from a ref or from name, name_contains and role. More than one match returns `ambiguous` with candidates. No match returns `not_found`. The layer never picks one of several on its own.
R2.3 Only enabled elements of the active window are acted on. AT-SPI coordinates are never used.
R2.4 Text is written only into editable fields. A multi-line field that already has text is not overwritten unless the caller passes replace=true. A field without a writable text interface is focused through AT-SPI and typed into with the keyboard only after focus is confirmed.
R2.5 Enter is sent only after the typed text has been read back and the field still has focus.

## R3 Verify
R3.1 An action's return value is never evidence.
R3.2 With an expectation, the layer polls the state until it is met or a timeout passes. Met gives `verified=atspi_state`. Not met gives `verified=none` and `next=screenshot`.
R3.3 Without an expectation, the layer reports what changed (diff) but `verified=none`.
R3.4 No automatic retries of an action.

## R4 Fall back
R4.1 Any case the AT-SPI route cannot handle returns `route=fallback` with a reason. Through /v1/gui/input it also carries a 0.5 screenshot, so the controller can continue with the five-step method.
R4.2 After a fallback in a batch, later actions in that batch are not run.

## R5 Focus an app
R5.1 `focus_app` brings an app to the front through the Activities search. Keys are sent only while the overview is confirmed open. Success is confirmed by AT-SPI reporting an active window of that app.
R5.2 `windows_activate` no longer reports activation without checking: it reports `verified`.

## R6 Keep what works
R6.1 Existing gateway routes, authentication and helper operations behave as before.
R6.2 The live helper is patched by a repeatable script, after a rollback copy.

## R7 Audit
R7.1 Every new action writes an audit line: type, route, reason, verified, element, window, waited time.
