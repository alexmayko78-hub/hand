# Review task for Codex (read-only), 2026-11-27

You are reviewing HAND, a layer that lets an AI controller drive GNOME Wayland desktop apps with
mouse and keyboard. Repository: /home/alex/Desktop/hand. Do NOT modify any file, do NOT run
anything that clicks, types, moves the pointer, restarts services or talks to the helper socket.
Reading files, `git` commands and running the unit tests are allowed:
`PYTHONPATH=src python3 -m unittest discover -s tests`.

## Scope
`git diff 8afdaa7 HEAD -- src scripts tests` (helper versions v24 to v27). Main files:
src/aimlayer/marks.py, zoom.py, claim.py, guide.py, a11y.py (shell_menu_open),
src/aimlayer/harness/gate6.py (watcher), scripts/patch_helper.py (edits applied to the live helper
~/.local/lib/muse-gui/muse-gui-helper.py; you may read that file).
A first review by another agent and the fixes made: review/2026-11-26-v24-v26-review.md. Check
that those fixes really work, and look for what that review missed.

## Rules the code must enforce (.kiro/steering/honesty-and-retry-rules.md)
- At most two clicks per target; a second attempt must re-measure; one click per zoom.
- No success report without evidence taken after the action (claim, v25/v27).
- Keys only go to the window the controller named (key guard); mouse-only runs press no keys.
- Every click attempt is recorded in the audit log.

## Questions
1. Can any path click more than allowed, click without the required preview, or click a point
   other than the one shown in the preview? (zoom_click, click_in_zoom, click_series, snapping)
2. Can a "done" claim be recorded without the controller having seen evidence newer than its
   last action? Think about batches, ids, helper restarts, actions the route does not see.
3. Can the helper send a key (Escape for Shell menus) to the wrong window or in a mouse-only run?
4. Are there clicks or claims that do not reach the audit log, or reach it with wrong fields?
5. Thread safety: ZoomRoute takes self._lock in several separate sections; the helper server is
   threaded. What can go wrong with two requests at once?
6. Does guide.py tell a controller anything the code does not do?
7. Do the tests assert what their names say? Name tests that would pass with the bug present.
8. Anything else that is wrong, risky or misleading.

## Output
Write in English. For each finding: severity (high/medium/low), file:line, what goes wrong,
how you know (code path or a reproduction with fake objects), suggested fix. Order by severity.
End with what you could not check. Do not pad: if an area is fine, say so in one line.
